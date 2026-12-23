import 'package:flutter_test/flutter_test.dart';
import 'package:signature_verifier/models.dart';
import 'package:signature_verifier/widgets/score_gauge.dart';

void main() {
  test('VerificationResult parses thresholds, stages, and reference urls', () {
    final res = VerificationResult.fromJson({
      'history_id': 7,
      'owner_id': 2,
      'owner_name': 'Budi Santoso',
      'similarity_score': 88.5,
      'distance': 0.23,
      'decision': 'GENUINE',
      'thresholds': {
        't_bawah': 75.0,
        't_atas': 85.0,
        't_eer': 80.0,
        'd_genuine_max': 0.3,
        'd_forged_min': 0.5,
      },
      'model_version': 'siamese-resnet18-v1.0',
      'test_image_url': '/files/verifications/abc.jpg',
      'preprocessed_image_url': '/files/preprocessed/abc.png',
      'reference_image_url': '/files/samples/ref1.jpg',
      'reference_image_urls': ['/files/samples/ref1.jpg', '/files/samples/ref2.jpg'],
      'stages': {
        'original': '/files/verifications/abc.jpg',
        'grayscale': '/files/stages/abc_gray.png',
        'thresholded': '/files/stages/abc_thresh.png',
        'autocrop_pad': '/files/preprocessed/abc.png',
      },
      'created_at': '2026-12-21T10:00:00+00:00',
    });

    expect(res.historyId, 7);
    expect(res.thresholds.dGenuineMax < res.thresholds.dForgedMin, isTrue);
    expect(res.stages?.grayscale, '/files/stages/abc_gray.png');
    expect(res.referenceImageUrls.length, 2);
    expect(decisionLabel(res.decision), 'Terindikasi Asli');
    expect(decisionLabel('UNCERTAIN'), 'Meragukan (Perlu Cek Manual)');
    expect(decisionLabel('FORGED'), 'Terindikasi Palsu');
  });
}
