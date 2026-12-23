import 'dart:io';

import 'package:flutter/material.dart';

import '../models.dart';
import '../services/api_service.dart';
import '../services/image_helper.dart';
import '../widgets/score_gauge.dart';

class VerifyScreen extends StatefulWidget {
  final ApiService api;

  const VerifyScreen({super.key, required this.api});

  @override
  State<VerifyScreen> createState() => _VerifyScreenState();
}

class _VerifyScreenState extends State<VerifyScreen> {
  List<OwnerItem> _owners = [];
  int? _selectedOwnerId;
  File? _testFile;
  bool _includeStages = true; // Default true per PRD v1.2 US-2
  bool _loadingOwners = false;
  bool _verifying = false;
  String? _error;
  VerificationResult? _result;

  @override
  void initState() {
    super.initState();
    _loadOwners();
  }

  Future<void> _loadOwners() async {
    setState(() {
      _loadingOwners = true;
      _error = null;
    });
    try {
      final list = await widget.api.listOwners();
      if (!mounted) return;
      setState(() {
        _owners = list;
        if (_selectedOwnerId == null || !list.any((o) => o.ownerId == _selectedOwnerId)) {
          _selectedOwnerId = list.isNotEmpty ? list.first.ownerId : null;
        }
      });
    } catch (e) {
      if (mounted) setState(() => _error = e.toString());
    } finally {
      if (mounted) setState(() => _loadingOwners = false);
    }
  }

  Future<void> _pickImage(bool fromCamera) async {
    final file = await ImageHelper.pickCropAndCompress(context, fromCamera: fromCamera);
    if (file != null && mounted) {
      setState(() {
        _testFile = file;
        _result = null;
        _error = null;
      });
    }
  }

  Future<void> _runVerify() async {
    if (_selectedOwnerId == null || _testFile == null) return;
    setState(() {
      _verifying = true;
      _error = null;
    });
    try {
      final res = await widget.api.verifySignature(
        ownerId: _selectedOwnerId!,
        file: _testFile!,
        includeStages: _includeStages,
      );
      if (mounted) setState(() => _result = res);
    } catch (e) {
      if (mounted) setState(() => _error = e.toString());
    } finally {
      if (mounted) setState(() => _verifying = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    return RefreshIndicator(
      onRefresh: _loadOwners,
      child: ListView(
        padding: const EdgeInsets.all(16),
        children: [
          Row(
            children: [
              Expanded(
                child: DropdownButtonFormField<int>(
                  key: ValueKey(_selectedOwnerId),
                  initialValue: _selectedOwnerId,
                  decoration: const InputDecoration(
                    labelText: 'Pilih Pemilik Referensi',
                    border: OutlineInputBorder(),
                  ),
                  items: _owners
                      .map(
                        (o) => DropdownMenuItem<int>(
                          value: o.ownerId,
                          child: Text('${o.name} (#${o.ownerId} · ${o.sampleCount} sampel)'),
                        ),
                      )
                      .toList(),
                  onChanged: _loadingOwners ? null : (val) => setState(() => _selectedOwnerId = val),
                ),
              ),
              const SizedBox(width: 8),
              IconButton(
                tooltip: 'Muat ulang pemilik',
                onPressed: _loadingOwners ? null : _loadOwners,
                icon: _loadingOwners
                    ? const SizedBox(width: 18, height: 18, child: CircularProgressIndicator(strokeWidth: 2))
                    : const Icon(Icons.refresh),
              ),
            ],
          ),
          if (_owners.isEmpty && !_loadingOwners)
            const Padding(
              padding: EdgeInsets.only(top: 8),
              child: Text(
                'Belum ada pemilik terdaftar. Daftarkan 3–5 sampel pada tab Pemilik terlebih dahulu.',
                style: TextStyle(color: Colors.black54, fontSize: 13),
              ),
            ),
          const SizedBox(height: 14),
          Row(
            children: [
              Expanded(
                child: OutlinedButton.icon(
                  onPressed: _verifying ? null : () => _pickImage(true),
                  icon: const Icon(Icons.camera_alt_outlined),
                  label: const Text('Kamera (Overlay)'),
                ),
              ),
              const SizedBox(width: 10),
              Expanded(
                child: OutlinedButton.icon(
                  onPressed: _verifying ? null : () => _pickImage(false),
                  icon: const Icon(Icons.photo_library_outlined),
                  label: const Text('Galeri'),
                ),
              ),
            ],
          ),
          if (_testFile != null) ...[
            const SizedBox(height: 12),
            ClipRRect(
              borderRadius: BorderRadius.circular(10),
              child: Container(
                height: 160,
                color: Colors.white,
                child: Image.file(_testFile!, fit: BoxFit.contain),
              ),
            ),
          ],
          SwitchListTile(
            contentPadding: EdgeInsets.zero,
            title: const Text('Tampilkan 4 tahapan preprocessing OpenCV'),
            subtitle: const Text('Original -> Grayscale -> Thresholded -> Auto-Crop & Pad'),
            value: _includeStages,
            onChanged: _verifying ? null : (v) => setState(() => _includeStages = v),
          ),
          FilledButton.icon(
            onPressed: (_selectedOwnerId != null && _testFile != null && !_verifying) ? _runVerify : null,
            icon: _verifying
                ? const SizedBox(
                    width: 18,
                    height: 18,
                    child: CircularProgressIndicator(strokeWidth: 2, color: Colors.white),
                  )
                : const Icon(Icons.verified_user_outlined),
            label: Text(_verifying ? 'Memverifikasi...' : 'Verifikasi Tanda Tangan'),
          ),
          if (_error != null) ...[
            const SizedBox(height: 12),
            Container(
              padding: const EdgeInsets.all(12),
              decoration: BoxDecoration(
                color: Colors.red.withValues(alpha: 0.1),
                borderRadius: BorderRadius.circular(8),
                border: Border.all(color: Colors.red.shade300),
              ),
              child: Text(_error!, style: TextStyle(color: Colors.red.shade900)),
            ),
          ],
          if (_result != null) ...[
            const SizedBox(height: 20),
            ScoreResultView(result: _result!, api: widget.api),
          ],
        ],
      ),
    );
  }
}
