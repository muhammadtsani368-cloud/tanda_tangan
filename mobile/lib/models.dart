class HealthStatus {
  final String status;
  final bool modelLoaded;
  final bool weightsLoaded;
  final String modelVersion;
  final String modeInput;

  const HealthStatus({
    required this.status,
    required this.modelLoaded,
    required this.weightsLoaded,
    required this.modelVersion,
    required this.modeInput,
  });

  factory HealthStatus.fromJson(Map<String, dynamic> json) => HealthStatus(
        status: json['status'] as String? ?? 'unknown',
        modelLoaded: json['model_loaded'] as bool? ?? false,
        weightsLoaded: json['weights_loaded'] as bool? ?? false,
        modelVersion: json['model_version'] as String? ?? '-',
        modeInput: json['mode_input'] as String? ?? '-',
      );
}

class OwnerItem {
  final int ownerId;
  final String name;
  final int sampleCount;
  final String createdAt;

  const OwnerItem({
    required this.ownerId,
    required this.name,
    required this.sampleCount,
    required this.createdAt,
  });

  factory OwnerItem.fromJson(Map<String, dynamic> json) => OwnerItem(
        ownerId: json['owner_id'] as int,
        name: json['name'] as String,
        sampleCount: json['sample_count'] as int? ?? 0,
        createdAt: json['created_at'] as String? ?? '',
      );
}

class Thresholds {
  final double tBawah;
  final double tAtas;
  final double tEer;
  final double dGenuineMax;
  final double dForgedMin;

  const Thresholds({
    required this.tBawah,
    required this.tAtas,
    required this.tEer,
    required this.dGenuineMax,
    required this.dForgedMin,
  });

  factory Thresholds.fromJson(Map<String, dynamic> json) => Thresholds(
        tBawah: (json['t_bawah'] as num).toDouble(),
        tAtas: (json['t_atas'] as num).toDouble(),
        tEer: (json['t_eer'] as num).toDouble(),
        dGenuineMax: (json['d_genuine_max'] as num).toDouble(),
        dForgedMin: (json['d_forged_min'] as num).toDouble(),
      );
}

class StageUrls {
  final String original;
  final String grayscale;
  final String thresholded;
  final String autocropPad;

  const StageUrls({
    required this.original,
    required this.grayscale,
    required this.thresholded,
    required this.autocropPad,
  });

  factory StageUrls.fromJson(Map<String, dynamic> json) => StageUrls(
        original: json['original'] as String,
        grayscale: json['grayscale'] as String,
        thresholded: json['thresholded'] as String,
        autocropPad: json['autocrop_pad'] as String,
      );
}

class VerificationResult {
  final int historyId;
  final int ownerId;
  final String ownerName;
  final double similarityScore;
  final double distance;
  final String decision; // GENUINE | UNCERTAIN | FORGED
  final Thresholds thresholds;
  final String modelVersion;
  final String testImageUrl;
  final String preprocessedImageUrl;
  final String? referenceImageUrl;
  final List<String> referenceImageUrls;
  final StageUrls? stages;
  final String createdAt;

  const VerificationResult({
    required this.historyId,
    required this.ownerId,
    required this.ownerName,
    required this.similarityScore,
    required this.distance,
    required this.decision,
    required this.thresholds,
    required this.modelVersion,
    required this.testImageUrl,
    required this.preprocessedImageUrl,
    required this.referenceImageUrl,
    required this.referenceImageUrls,
    required this.stages,
    required this.createdAt,
  });

  factory VerificationResult.fromJson(Map<String, dynamic> json) {
    final stagesRaw = json['stages'];
    final refList = (json['reference_image_urls'] as List<dynamic>? ?? const [])
        .map((e) => e.toString())
        .toList();
    return VerificationResult(
      historyId: json['history_id'] as int,
      ownerId: json['owner_id'] as int,
      ownerName: json['owner_name'] as String? ?? '',
      similarityScore: (json['similarity_score'] as num).toDouble(),
      distance: (json['distance'] as num).toDouble(),
      decision: json['decision'] as String,
      thresholds: Thresholds.fromJson(json['thresholds'] as Map<String, dynamic>),
      modelVersion: json['model_version'] as String? ?? '-',
      testImageUrl: json['test_image_url'] as String,
      preprocessedImageUrl: json['preprocessed_image_url'] as String,
      referenceImageUrl: json['reference_image_url'] as String?,
      referenceImageUrls: refList,
      stages: stagesRaw is Map<String, dynamic> ? StageUrls.fromJson(stagesRaw) : null,
      createdAt: json['created_at'] as String? ?? '',
    );
  }
}

class HistorySummary {
  final int historyId;
  final int ownerId;
  final String ownerName;
  final double similarityScore;
  final String decision;
  final String thumbnailUrl;
  final String createdAt;

  const HistorySummary({
    required this.historyId,
    required this.ownerId,
    required this.ownerName,
    required this.similarityScore,
    required this.decision,
    required this.thumbnailUrl,
    required this.createdAt,
  });

  factory HistorySummary.fromJson(Map<String, dynamic> json) => HistorySummary(
        historyId: json['history_id'] as int,
        ownerId: json['owner_id'] as int,
        ownerName: json['owner_name'] as String? ?? '',
        similarityScore: (json['similarity_score'] as num).toDouble(),
        decision: json['decision'] as String,
        thumbnailUrl: json['thumbnail_url'] as String,
        createdAt: json['created_at'] as String? ?? '',
      );
}

class HistoryPage {
  final int total;
  final int limit;
  final int offset;
  final List<HistorySummary> items;

  const HistoryPage({
    required this.total,
    required this.limit,
    required this.offset,
    required this.items,
  });

  factory HistoryPage.fromJson(Map<String, dynamic> json) => HistoryPage(
        total: json['total'] as int? ?? 0,
        limit: json['limit'] as int? ?? 20,
        offset: json['offset'] as int? ?? 0,
        items: (json['items'] as List<dynamic>? ?? const [])
            .map((e) => HistorySummary.fromJson(e as Map<String, dynamic>))
            .toList(),
      );
}

class ApiException implements Exception {
  final String message;
  final int? statusCode;
  final Map<int, String> failedSampleReasons;

  const ApiException(
    this.message, {
    this.statusCode,
    this.failedSampleReasons = const {},
  });

  @override
  String toString() => message;
}
