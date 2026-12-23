import 'dart:io';

import 'package:flutter/material.dart';

import '../models.dart';
import '../services/api_service.dart';
import '../services/image_helper.dart';

class OwnersScreen extends StatefulWidget {
  final ApiService api;

  const OwnersScreen({super.key, required this.api});

  @override
  State<OwnersScreen> createState() => _OwnersScreenState();
}

class _OwnersScreenState extends State<OwnersScreen> {
  List<OwnerItem> _owners = [];
  bool _loading = true;
  String? _error;

  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    setState(() {
      _loading = true;
      _error = null;
    });
    try {
      final list = await widget.api.listOwners();
      if (mounted) setState(() => _owners = list);
    } catch (e) {
      if (mounted) setState(() => _error = e.toString());
    } finally {
      if (mounted) setState(() => _loading = false);
    }
  }

  Future<void> _deleteOwner(OwnerItem owner) async {
    final ok = await showDialog<bool>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: const Text('Hapus Pemilik?'),
        content: Text(
          'Hapus "${owner.name}" beserta seluruh sampel tanda tangan dan riwayat verifikasinya?',
        ),
        actions: [
          TextButton(onPressed: () => Navigator.pop(ctx, false), child: const Text('Batal')),
          FilledButton(
            style: FilledButton.styleFrom(backgroundColor: Colors.red),
            onPressed: () => Navigator.pop(ctx, true),
            child: const Text('Hapus'),
          ),
        ],
      ),
    );
    if (ok != true) return;
    try {
      await widget.api.deleteOwner(owner.ownerId);
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          SnackBar(content: Text('Pemilik "${owner.name}" dihapus.')),
        );
        _load();
      }
    } catch (e) {
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(e.toString())));
      }
    }
  }

  Future<void> _openRegister() async {
    final created = await Navigator.of(context).push<bool>(
      MaterialPageRoute(builder: (_) => RegisterOwnerScreen(api: widget.api)),
    );
    if (created == true) _load();
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      body: RefreshIndicator(
        onRefresh: _load,
        child: _loading
            ? const Center(child: CircularProgressIndicator())
            : _error != null
                ? ListView(
                    padding: const EdgeInsets.all(24),
                    children: [
                      Text(_error!, style: const TextStyle(color: Colors.red)),
                      const SizedBox(height: 12),
                      OutlinedButton(onPressed: _load, child: const Text('Coba Lagi')),
                    ],
                  )
                : _owners.isEmpty
                    ? ListView(
                        padding: const EdgeInsets.all(24),
                        children: const [
                          Center(
                            child: Text(
                              'Belum ada pemilik tanda tangan.\nTekan tombol + untuk mendaftarkan 3–5 sampel.',
                              textAlign: TextAlign.center,
                            ),
                          ),
                        ],
                      )
                    : ListView.separated(
                        padding: const EdgeInsets.fromLTRB(12, 12, 12, 80),
                        itemCount: _owners.length,
                        separatorBuilder: (_, _) => const SizedBox(height: 6),
                        itemBuilder: (_, i) {
                          final o = _owners[i];
                          return Card(
                            child: ListTile(
                              leading: CircleAvatar(child: Text('#${o.ownerId}')),
                              title: Text(o.name, style: const TextStyle(fontWeight: FontWeight.w600)),
                              subtitle: Text('${o.sampleCount} sampel · ${_shortDate(o.createdAt)}'),
                              trailing: IconButton(
                                icon: const Icon(Icons.delete_outline, color: Colors.red),
                                onPressed: () => _deleteOwner(o),
                              ),
                            ),
                          );
                        },
                      ),
      ),
      floatingActionButton: FloatingActionButton.extended(
        onPressed: _openRegister,
        icon: const Icon(Icons.person_add_alt_1),
        label: const Text('Daftar Pemilik'),
      ),
    );
  }

  String _shortDate(String iso) => iso.length >= 16 ? iso.substring(0, 16).replaceFirst('T', ' ') : iso;
}

class RegisterOwnerScreen extends StatefulWidget {
  final ApiService api;

  const RegisterOwnerScreen({super.key, required this.api});

  @override
  State<RegisterOwnerScreen> createState() => _RegisterOwnerScreenState();
}

class _RegisterOwnerScreenState extends State<RegisterOwnerScreen> {
  final _nameCtrl = TextEditingController();
  final List<File> _samples = [];
  Map<int, String> _failedReasons = {};
  String? _error;
  bool _submitting = false;

  @override
  void dispose() {
    _nameCtrl.dispose();
    super.dispose();
  }

  Future<void> _addOrReplaceSample(bool fromCamera, {int? replaceIndex}) async {
    if (replaceIndex == null && _samples.length >= 5) return;
    final file = await ImageHelper.pickCropAndCompress(context, fromCamera: fromCamera);
    if (file == null || !mounted) return;
    setState(() {
      if (replaceIndex != null) {
        _samples[replaceIndex] = file;
        _failedReasons.remove(replaceIndex);
      } else {
        _samples.add(file);
      }
      _error = null;
    });
  }

  Future<void> _submit() async {
    final trimmed = _nameCtrl.text.trim();
    if (trimmed.length < 2 || trimmed.length > 100) {
      setState(() => _error = 'Nama pemilik harus 2–100 karakter.');
      return;
    }
    if (_samples.length < 3 || _samples.length > 5) {
      setState(() => _error = 'Tambahkan 3 hingga 5 foto sampel tanda tangan.');
      return;
    }

    setState(() {
      _submitting = true;
      _error = null;
      _failedReasons = {};
    });

    try {
      await widget.api.registerOwner(trimmed, _samples);
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          SnackBar(content: Text('Pemilik "$trimmed" berhasil didaftarkan.')),
        );
        Navigator.of(context).pop(true);
      }
    } on ApiException catch (e) {
      if (mounted) {
        setState(() {
          _error = e.message;
          _failedReasons = Map<int, String>.from(e.failedSampleReasons);
        });
      }
    } catch (e) {
      if (mounted) setState(() => _error = e.toString());
    } finally {
      if (mounted) setState(() => _submitting = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: const Text('Registrasi Pemilik')),
      body: ListView(
        padding: const EdgeInsets.all(16),
        children: [
          TextField(
            controller: _nameCtrl,
            decoration: const InputDecoration(
              labelText: 'Nama Pemilik (2–100 karakter)',
              border: OutlineInputBorder(),
            ),
          ),
          const SizedBox(height: 16),
          Text(
            'Sampel Tanda Tangan Asli (${_samples.length}/5, minimal 3)',
            style: Theme.of(context).textTheme.titleSmall,
          ),
          const SizedBox(height: 8),
          Row(
            children: [
              Expanded(
                child: OutlinedButton.icon(
                  onPressed: (_samples.length >= 5 || _submitting) ? null : () => _addOrReplaceSample(true),
                  icon: const Icon(Icons.camera_alt_outlined),
                  label: const Text('Tambah dari Kamera'),
                ),
              ),
              const SizedBox(width: 8),
              Expanded(
                child: OutlinedButton.icon(
                  onPressed: (_samples.length >= 5 || _submitting) ? null : () => _addOrReplaceSample(false),
                  icon: const Icon(Icons.photo_library_outlined),
                  label: const Text('Tambah dari Galeri'),
                ),
              ),
            ],
          ),
          const SizedBox(height: 12),
          ...List.generate(_samples.length, (i) {
            final failReason = _failedReasons[i];
            return Card(
              color: failReason != null ? Colors.red.withValues(alpha: 0.08) : null,
              child: ListTile(
                leading: Image.file(_samples[i], width: 56, height: 42, fit: BoxFit.cover),
                title: Text('Sampel #${i + 1}'),
                subtitle: failReason != null
                    ? Text(failReason, style: const TextStyle(color: Colors.red, fontSize: 12))
                    : const Text('Siap diunggah (<= 1280px, JPEG 85%)', style: TextStyle(fontSize: 12)),
                trailing: Row(
                  mainAxisSize: MainAxisSize.min,
                  children: [
                    IconButton(
                      tooltip: 'Ganti foto',
                      icon: const Icon(Icons.cameraswitch_outlined),
                      onPressed: _submitting ? null : () => _addOrReplaceSample(false, replaceIndex: i),
                    ),
                    IconButton(
                      tooltip: 'Hapus',
                      icon: const Icon(Icons.close, color: Colors.red),
                      onPressed: _submitting
                          ? null
                          : () => setState(() {
                                _samples.removeAt(i);
                                _failedReasons.clear();
                              }),
                    ),
                  ],
                ),
              ),
            );
          }),
          if (_error != null) ...[
            const SizedBox(height: 12),
            Text(_error!, style: const TextStyle(color: Colors.red)),
          ],
          const SizedBox(height: 16),
          FilledButton(
            onPressed: _submitting ? null : _submit,
            child: _submitting
                ? const SizedBox(
                    width: 20,
                    height: 20,
                    child: CircularProgressIndicator(strokeWidth: 2, color: Colors.white),
                  )
                : const Text('Simpan Profil & Ekstrak Embedding'),
          ),
        ],
      ),
    );
  }
}
