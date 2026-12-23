import 'package:flutter/material.dart';

import '../models.dart';
import '../services/api_service.dart';

Color decisionColor(String decision) {
  switch (decision) {
    case 'GENUINE':
      return const Color(0xFF1B7F4B);
    case 'UNCERTAIN':
      return const Color(0xFFB4690E);
    default:
      return const Color(0xFFC62828);
  }
}

String decisionLabel(String decision) {
  switch (decision) {
    case 'GENUINE':
      return 'Terindikasi Asli';
    case 'UNCERTAIN':
      return 'Meragukan (Perlu Cek Manual)';
    default:
      return 'Terindikasi Palsu';
  }
}

class ScoreResultView extends StatefulWidget {
  final VerificationResult result;
  final ApiService api;

  const ScoreResultView({
    super.key,
    required this.result,
    required this.api,
  });

  @override
  State<ScoreResultView> createState() => _ScoreResultViewState();
}

class _ScoreResultViewState extends State<ScoreResultView> {
  late String? _selectedRefUrl;

  @override
  void initState() {
    super.initState();
    _selectedRefUrl = widget.result.referenceImageUrl;
  }

  @override
  void didUpdateWidget(covariant ScoreResultView oldWidget) {
    super.didUpdateWidget(oldWidget);
    if (oldWidget.result.historyId != widget.result.historyId) {
      _selectedRefUrl = widget.result.referenceImageUrl;
    }
  }

  @override
  Widget build(BuildContext context) {
    final res = widget.result;
    final color = decisionColor(res.decision);
    final th = res.thresholds;

    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        // 3-zone status header
        Container(
          padding: const EdgeInsets.all(16),
          decoration: BoxDecoration(
            color: color.withValues(alpha: 0.10),
            borderRadius: BorderRadius.circular(12),
            border: Border.all(color: color.withValues(alpha: 0.45)),
          ),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Row(
                children: [
                  Icon(
                    res.decision == 'GENUINE'
                        ? Icons.verified_outlined
                        : res.decision == 'UNCERTAIN'
                            ? Icons.help_outline
                            : Icons.cancel_outlined,
                    color: color,
                    size: 28,
                  ),
                  const SizedBox(width: 10),
                  Expanded(
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Text(
                          decisionLabel(res.decision),
                          style: TextStyle(
                            fontSize: 18,
                            fontWeight: FontWeight.bold,
                            color: color,
                          ),
                        ),
                        Text(
                          'Pemilik: ${res.ownerName}',
                          style: Theme.of(context).textTheme.bodyMedium,
                        ),
                      ],
                    ),
                  ),
                  Text(
                    '${res.similarityScore.toStringAsFixed(2)}%',
                    style: TextStyle(
                      fontSize: 22,
                      fontWeight: FontWeight.w800,
                      color: color,
                    ),
                  ),
                ],
              ),
              const SizedBox(height: 14),
              _DynamicThresholdGauge(
                score: res.similarityScore,
                thresholds: th,
              ),
              const SizedBox(height: 10),
              Wrap(
                spacing: 12,
                runSpacing: 4,
                children: [
                  Text('Distance: ${res.distance.toStringAsFixed(4)}', style: const TextStyle(fontSize: 12)),
                  Text('T_bawah: ${th.tBawah.toStringAsFixed(1)}%', style: const TextStyle(fontSize: 12)),
                  Text('T_EER: ${th.tEer.toStringAsFixed(1)}%', style: const TextStyle(fontSize: 12)),
                  Text('T_atas: ${th.tAtas.toStringAsFixed(1)}%', style: const TextStyle(fontSize: 12)),
                  Text('Model: ${res.modelVersion}', style: const TextStyle(fontSize: 12)),
                ],
              ),
            ],
          ),
        ),
        const SizedBox(height: 8),
        const Text(
          'Catatan: Hasil ini bersifat alat bantu skrining (decision-support tool), bukan vonis forensik mutlak.',
          style: TextStyle(fontSize: 11, color: Colors.black54, fontStyle: FontStyle.italic),
        ),
        const SizedBox(height: 16),

        // Side-by-side comparison: Test Photo vs Reference Photo
        Text('Perbandingan Side-by-Side', style: Theme.of(context).textTheme.titleMedium),
        const SizedBox(height: 8),
        Row(
          children: [
            Expanded(
              child: _ImageCard(
                label: 'Tanda Tangan Uji',
                url: widget.api.resolveFileUrl(res.testImageUrl),
              ),
            ),
            const SizedBox(width: 10),
            Expanded(
              child: _ImageCard(
                label: 'Referensi Pemilik',
                url: _selectedRefUrl != null ? widget.api.resolveFileUrl(_selectedRefUrl!) : null,
              ),
            ),
          ],
        ),
        if (res.referenceImageUrls.length > 1) ...[
          const SizedBox(height: 8),
          Wrap(
            spacing: 6,
            children: List.generate(res.referenceImageUrls.length, (i) {
              final url = res.referenceImageUrls[i];
              final isRep = url == res.referenceImageUrl;
              return ChoiceChip(
                label: Text(isRep ? 'Sampel ${i + 1} ★' : 'Sampel ${i + 1}'),
                selected: _selectedRefUrl == url,
                onSelected: (_) => setState(() => _selectedRefUrl = url),
              );
            }),
          ),
        ],

        // 4-stage OpenCV preprocessing panel
        if (res.stages != null) ...[
          const SizedBox(height: 18),
          Text('Tahapan Preprocessing OpenCV', style: Theme.of(context).textTheme.titleMedium),
          const SizedBox(height: 8),
          GridView.count(
            crossAxisCount: 2,
            shrinkWrap: true,
            physics: const NeverScrollableScrollPhysics(),
            mainAxisSpacing: 8,
            crossAxisSpacing: 8,
            childAspectRatio: 1.25,
            children: [
              _ImageCard(label: '1. Original (EXIF)', url: widget.api.resolveFileUrl(res.stages!.original)),
              _ImageCard(label: '2. Grayscale', url: widget.api.resolveFileUrl(res.stages!.grayscale)),
              _ImageCard(label: '3. Thresholded / Mask', url: widget.api.resolveFileUrl(res.stages!.thresholded)),
              _ImageCard(label: '4. Auto-Crop & Pad', url: widget.api.resolveFileUrl(res.stages!.autocropPad)),
            ],
          ),
        ] else ...[
          const SizedBox(height: 16),
          Text('Hasil Preprocessed (Input Model)', style: Theme.of(context).textTheme.titleMedium),
          const SizedBox(height: 8),
          SizedBox(
            height: 150,
            child: _ImageCard(
              label: 'Auto-Crop & Pad',
              url: widget.api.resolveFileUrl(res.preprocessedImageUrl),
            ),
          ),
        ],
      ],
    );
  }
}

class _DynamicThresholdGauge extends StatelessWidget {
  final double score;
  final Thresholds thresholds;

  const _DynamicThresholdGauge({
    required this.score,
    required this.thresholds,
  });

  @override
  Widget build(BuildContext context) {
    final tBawahFrac = (thresholds.tBawah / 100).clamp(0.0, 1.0);
    final tAtasFrac = (thresholds.tAtas / 100).clamp(tBawahFrac, 1.0);
    final tEerFrac = (thresholds.tEer / 100).clamp(0.0, 1.0);
    final scoreFrac = (score / 100).clamp(0.0, 1.0);

    return LayoutBuilder(
      builder: (context, constraints) {
        final w = constraints.maxWidth;
        return Column(
          children: [
            SizedBox(
              height: 26,
              child: Stack(
                clipBehavior: Clip.none,
                children: [
                  Positioned(
                    top: 7,
                    left: 0,
                    right: 0,
                    height: 12,
                    child: ClipRRect(
                      borderRadius: BorderRadius.circular(6),
                      child: Row(
                        children: [
                          Expanded(
                            flex: (tBawahFrac * 1000).round().clamp(1, 1000),
                            child: Container(color: const Color(0xFFE57373)),
                          ),
                          Expanded(
                            flex: ((tAtasFrac - tBawahFrac) * 1000).round().clamp(1, 1000),
                            child: Container(color: const Color(0xFFFFB74D)),
                          ),
                          Expanded(
                            flex: ((1 - tAtasFrac) * 1000).round().clamp(1, 1000),
                            child: Container(color: const Color(0xFF66BB6A)),
                          ),
                        ],
                      ),
                    ),
                  ),
                  // T_EER subtle reference tick
                  Positioned(
                    left: (w * tEerFrac - 1).clamp(0.0, w - 2),
                    top: 5,
                    height: 16,
                    width: 2,
                    child: Container(color: Colors.black54),
                  ),
                  // Current score marker
                  Positioned(
                    left: (w * scoreFrac - 6).clamp(0.0, w - 12),
                    top: 1,
                    child: Container(
                      width: 12,
                      height: 24,
                      decoration: BoxDecoration(
                        color: Colors.black87,
                        borderRadius: BorderRadius.circular(4),
                        border: Border.all(color: Colors.white, width: 1.5),
                      ),
                    ),
                  ),
                ],
              ),
            ),
            const Row(
              mainAxisAlignment: MainAxisAlignment.spaceBetween,
              children: [
                Text('0% (Palsu)', style: TextStyle(fontSize: 10, color: Colors.black54)),
                Text('100% (Asli)', style: TextStyle(fontSize: 10, color: Colors.black54)),
              ],
            ),
          ],
        );
      },
    );
  }
}

class _ImageCard extends StatelessWidget {
  final String label;
  final String? url;

  const _ImageCard({required this.label, required this.url});

  @override
  Widget build(BuildContext context) {
    return Card(
      margin: EdgeInsets.zero,
      clipBehavior: Clip.antiAlias,
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Container(
            padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 4),
            color: Theme.of(context).colorScheme.surfaceContainerHighest,
            child: Text(label, style: const TextStyle(fontSize: 11, fontWeight: FontWeight.w600)),
          ),
          AspectRatio(
            aspectRatio: 1.6,
            child: url == null
                ? const Center(child: Text('Tidak tersedia', style: TextStyle(fontSize: 12)))
                : Container(
                    color: Colors.white,
                    child: Image.network(
                      url!,
                      fit: BoxFit.contain,
                      errorBuilder: (_, _, _) => const Center(
                        child: Icon(Icons.broken_image_outlined, color: Colors.grey),
                      ),
                    ),
                  ),
          ),
        ],
      ),
    );
  }
}
