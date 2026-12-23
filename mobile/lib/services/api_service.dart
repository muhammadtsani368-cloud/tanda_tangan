import 'dart:io';

import 'package:dio/dio.dart';
import 'package:shared_preferences/shared_preferences.dart';

import '../models.dart';

class ApiService {
  static const _prefKeyBaseUrl = 'backend_base_url';
  static const defaultBaseUrl = 'http://10.0.2.2:8000';

  String _baseUrl = defaultBaseUrl;
  late Dio _dio;

  ApiService() {
    _dio = _createDio(_baseUrl);
  }

  String get baseUrl => _baseUrl;

  Dio _createDio(String url) => Dio(
        BaseOptions(
          baseUrl: url,
          connectTimeout: const Duration(seconds: 15),
          receiveTimeout: const Duration(seconds: 15),
          sendTimeout: const Duration(seconds: 15),
        ),
      );

  Future<void> init() async {
    final prefs = await SharedPreferences.getInstance();
    final saved = prefs.getString(_prefKeyBaseUrl);
    if (saved != null && saved.trim().isNotEmpty) {
      _baseUrl = _normalizeUrl(saved);
      _dio = _createDio(_baseUrl);
    }
  }

  Future<void> setBaseUrl(String rawUrl) async {
    final normalized = _normalizeUrl(rawUrl);
    _baseUrl = normalized;
    _dio = _createDio(normalized);
    final prefs = await SharedPreferences.getInstance();
    await prefs.setString(_prefKeyBaseUrl, normalized);
  }

  String _normalizeUrl(String url) {
    var trimmed = url.trim();
    if (!trimmed.startsWith('http://') && !trimmed.startsWith('https://')) {
      trimmed = 'http://$trimmed';
    }
    return trimmed.endsWith('/') ? trimmed.substring(0, trimmed.length - 1) : trimmed;
  }

  String resolveFileUrl(String path) {
    if (path.startsWith('http://') || path.startsWith('https://')) return path;
    final cleanPath = path.startsWith('/') ? path : '/$path';
    return '$_baseUrl$cleanPath';
  }

  ApiException _mapError(DioException err) {
    final code = err.response?.statusCode;
    final data = err.response?.data;

    if (data is Map<String, dynamic>) {
      final detail = data['detail'];
      if (detail is String) {
        return ApiException(detail, statusCode: code);
      }
      if (detail is Map<String, dynamic>) {
        final msg = detail['message'] as String? ?? 'Permintaan tidak valid.';
        final failedList = detail['failed_samples'] as List<dynamic>? ?? const [];
        final failedMap = <int, String>{};
        for (final item in failedList) {
          if (item is Map<String, dynamic> && item['index'] is int) {
            failedMap[item['index'] as int] = item['reason']?.toString() ?? 'Gagal diproses';
          }
        }
        return ApiException(msg, statusCode: code, failedSampleReasons: failedMap);
      }
    }

    if (err.type == DioExceptionType.connectionTimeout ||
        err.type == DioExceptionType.receiveTimeout ||
        err.type == DioExceptionType.sendTimeout) {
      return const ApiException('Koneksi ke server timeout (15 detik). Periksa jaringan/IP server.');
    }
    if (err.type == DioExceptionType.connectionError) {
      return ApiException('Tidak dapat terhubung ke server ($_baseUrl). Pastikan FastAPI aktif dan firewall terbuka.');
    }
    return ApiException('Terjadi kesalahan jaringan (${code ?? err.type.name}).', statusCode: code);
  }

  Future<HealthStatus> checkHealth() async {
    try {
      final res = await _dio.get<Map<String, dynamic>>('/health');
      return HealthStatus.fromJson(res.data ?? const {});
    } on DioException catch (e) {
      throw _mapError(e);
    }
  }

  Future<List<OwnerItem>> listOwners() async {
    try {
      final res = await _dio.get<List<dynamic>>('/owners');
      return (res.data ?? const [])
          .map((e) => OwnerItem.fromJson(e as Map<String, dynamic>))
          .toList();
    } on DioException catch (e) {
      throw _mapError(e);
    }
  }

  Future<OwnerItem> registerOwner(String name, List<File> files) async {
    try {
      final multipartFiles = await Future.wait(
        files.map(
          (f) => MultipartFile.fromFile(
            f.path,
            filename: f.uri.pathSegments.last,
          ),
        ),
      );
      final form = FormData.fromMap({
        'name': name.trim(),
        'files': multipartFiles,
      });
      final res = await _dio.post<Map<String, dynamic>>('/owners/register', data: form);
      return OwnerItem.fromJson(res.data!);
    } on DioException catch (e) {
      throw _mapError(e);
    }
  }

  Future<void> deleteOwner(int ownerId) async {
    try {
      await _dio.delete<void>('/owners/$ownerId');
    } on DioException catch (e) {
      throw _mapError(e);
    }
  }

  Future<VerificationResult> verifySignature({
    required int ownerId,
    required File file,
    bool includeStages = true,
  }) async {
    try {
      final form = FormData.fromMap({
        'owner_id': ownerId.toString(),
        'include_stages': includeStages.toString(),
        'file': await MultipartFile.fromFile(
          file.path,
          filename: file.uri.pathSegments.last,
        ),
      });
      final res = await _dio.post<Map<String, dynamic>>('/verify', data: form);
      return VerificationResult.fromJson(res.data!);
    } on DioException catch (e) {
      throw _mapError(e);
    }
  }

  Future<HistoryPage> listHistory({int limit = 20, int offset = 0}) async {
    try {
      final res = await _dio.get<Map<String, dynamic>>(
        '/history',
        queryParameters: {'limit': limit, 'offset': offset},
      );
      return HistoryPage.fromJson(res.data!);
    } on DioException catch (e) {
      throw _mapError(e);
    }
  }

  Future<VerificationResult> getHistoryDetail(int historyId) async {
    try {
      final res = await _dio.get<Map<String, dynamic>>('/history/$historyId');
      return VerificationResult.fromJson(res.data!);
    } on DioException catch (e) {
      throw _mapError(e);
    }
  }

  Future<void> deleteHistory(int historyId) async {
    try {
      await _dio.delete<void>('/history/$historyId');
    } on DioException catch (e) {
      throw _mapError(e);
    }
  }
}
