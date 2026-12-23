import 'dart:io';

import 'package:flutter/material.dart';
import 'package:flutter_image_compress/flutter_image_compress.dart';
import 'package:image_cropper/image_cropper.dart';
import 'package:image_picker/image_picker.dart';
import 'package:path_provider/path_provider.dart';

import '../widgets/camera_overlay_screen.dart';

class ImageHelper {
  static final _picker = ImagePicker();

  /// Picks an image (camera with guide overlay or gallery), lets user crop it,
  /// and compresses/resizes client-side to max side 1280px, JPEG quality 85%.
  static Future<File?> pickCropAndCompress(
    BuildContext context, {
    required bool fromCamera,
  }) async {
    String? rawPath;
    if (fromCamera) {
      rawPath = await Navigator.of(context).push<String>(
        MaterialPageRoute(builder: (_) => const CameraOverlayScreen()),
      );
    } else {
      final picked = await _picker.pickImage(source: ImageSource.gallery);
      rawPath = picked?.path;
    }

    if (rawPath == null) return null;

    var workingPath = rawPath;
    if (Platform.isAndroid || Platform.isIOS) {
      final cropped = await ImageCropper().cropImage(
        sourcePath: rawPath,
        uiSettings: [
          AndroidUiSettings(
            toolbarTitle: 'Potong Area Tanda Tangan',
            lockAspectRatio: false,
            initAspectRatio: CropAspectRatioPreset.original,
          ),
        ],
      );
      if (cropped == null) return null;
      workingPath = cropped.path;
    }

    return _compressToStandardJpeg(workingPath);
  }

  static Future<File> _compressToStandardJpeg(String sourcePath) async {
    if (!Platform.isAndroid && !Platform.isIOS) {
      return File(sourcePath);
    }
    final tempDir = await getTemporaryDirectory();
    final targetPath =
        '${tempDir.path}${Platform.pathSeparator}sig_${DateTime.now().microsecondsSinceEpoch}.jpg';

    final result = await FlutterImageCompress.compressAndGetFile(
      sourcePath,
      targetPath,
      minWidth: 1280,
      minHeight: 1280,
      quality: 85,
      format: CompressFormat.jpeg,
      keepExif: false,
    );
    return result != null ? File(result.path) : File(sourcePath);
  }
}
