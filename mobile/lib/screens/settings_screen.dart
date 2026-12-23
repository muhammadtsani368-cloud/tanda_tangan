import 'package:flutter/material.dart';

import '../models.dart';
import '../services/api_service.dart';

class SettingsScreen extends StatefulWidget {
  final ApiService api;

  const SettingsScreen({super.key, required this.api});

  @override
  State<SettingsScreen> createState() => _SettingsScreenState();
}

class _SettingsScreenState extends State<SettingsScreen> {
  late final TextEditingController _urlCtrl;
  bool _testing = false;
  HealthStatus? _health;
  String? _error;

  @override
  void initState() {
    super.initState();
    _urlCtrl = TextEditingController(text: widget.api.baseUrl);
  }

  @override
  void dispose() {
    _urlCtrl.dispose();
    super.dispose();
  }

  Future<void> _saveAndTest() async {
    if (_urlCtrl.text.trim().isEmpty) return;
    setState(() {
      _testing = true;
      _health = null;
      _error = null;
    });
    try {
      await widget.api.setBaseUrl(_urlCtrl.text);
      _urlCtrl.text = widget.api.baseUrl;
      final res = await widget.api.checkHealth();
      if (mounted) setState(() => _health = res);
    } catch (e) {
      if (mounted) setState(() => _error = e.toString());
    } finally {
      if (mounted) setState(() => _testing = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: const Text('Pengaturan Server FastAPI')),
      body: ListView(
        padding: const EdgeInsets.all(16),
        children: [
          const Text(
            'Masukkan alamat IP/URL server FastAPI di jaringan Wi-Fi atau hotspot yang sama '
            '(contoh: http://192.168.1.10:8000, atau http://10.0.2.2:8000 untuk Android Emulator).',
            style: TextStyle(fontSize: 13, color: Colors.black54),
          ),
          const SizedBox(height: 14),
          TextField(
            controller: _urlCtrl,
            keyboardType: TextInputType.url,
            decoration: const InputDecoration(
              labelText: 'URL Server Backend',
              hintText: 'http://192.168.1.10:8000',
              border: OutlineInputBorder(),
            ),
          ),
          const SizedBox(height: 14),
          FilledButton.icon(
            onPressed: _testing ? null : _saveAndTest,
            icon: _testing
                ? const SizedBox(
                    width: 18,
                    height: 18,
                    child: CircularProgressIndicator(strokeWidth: 2, color: Colors.white),
                  )
                : const Icon(Icons.wifi_find),
            label: Text(_testing ? 'Menguji Koneksi...' : 'Simpan & Uji Koneksi (/health)'),
          ),
          if (_health != null) ...[
            const SizedBox(height: 16),
            Container(
              padding: const EdgeInsets.all(14),
              decoration: BoxDecoration(
                color: Colors.green.withValues(alpha: 0.1),
                borderRadius: BorderRadius.circular(10),
                border: Border.all(color: Colors.green.shade400),
              ),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  const Text('Terhubung ke Server FastAPI', style: TextStyle(fontWeight: FontWeight.bold)),
                  const SizedBox(height: 6),
                  Text('Status: ${_health!.status}'),
                  Text('Model: ${_health!.modelVersion}'),
                  Text('Mode Input: ${_health!.modeInput}'),
                  Text('Weights Terlatih: ${_health!.weightsLoaded ? "Ya" : "Default ImageNet"}'),
                ],
              ),
            ),
          ],
          if (_error != null) ...[
            const SizedBox(height: 16),
            Container(
              padding: const EdgeInsets.all(14),
              decoration: BoxDecoration(
                color: Colors.red.withValues(alpha: 0.1),
                borderRadius: BorderRadius.circular(10),
                border: Border.all(color: Colors.red.shade300),
              ),
              child: Text(_error!, style: TextStyle(color: Colors.red.shade900)),
            ),
          ],
        ],
      ),
    );
  }
}
