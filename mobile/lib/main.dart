import 'package:flutter/material.dart';

import 'screens/history_screen.dart';
import 'screens/owners_screen.dart';
import 'screens/settings_screen.dart';
import 'screens/verify_screen.dart';
import 'services/api_service.dart';

Future<void> main() async {
  WidgetsFlutterBinding.ensureInitialized();
  final api = ApiService();
  await api.init();
  runApp(SignatureVerifierApp(api: api));
}

class SignatureVerifierApp extends StatelessWidget {
  final ApiService api;

  const SignatureVerifierApp({super.key, required this.api});

  @override
  Widget build(BuildContext context) {
    return MaterialApp(
      title: 'Verifikasi Tanda Tangan',
      debugShowCheckedModeBanner: false,
      theme: ThemeData(
        colorSchemeSeed: const Color(0xFF1A56DB),
        useMaterial3: true,
      ),
      home: HomeShell(api: api),
    );
  }
}

class HomeShell extends StatefulWidget {
  final ApiService api;

  const HomeShell({super.key, required this.api});

  @override
  State<HomeShell> createState() => _HomeShellState();
}

class _HomeShellState extends State<HomeShell> {
  int _index = 0;

  static const _titles = [
    'Verifikasi Tanda Tangan',
    'Daftar Pemilik',
    'Riwayat Verifikasi',
  ];

  @override
  Widget build(BuildContext context) {
    final pages = [
      VerifyScreen(api: widget.api),
      OwnersScreen(api: widget.api),
      HistoryScreen(api: widget.api),
    ];

    return Scaffold(
      appBar: AppBar(
        title: Text(_titles[_index]),
        actions: [
          IconButton(
            tooltip: 'Pengaturan Server',
            icon: const Icon(Icons.settings_ethernet),
            onPressed: () {
              Navigator.of(context).push(
                MaterialPageRoute(builder: (_) => SettingsScreen(api: widget.api)),
              );
            },
          ),
        ],
      ),
      body: pages[_index],
      bottomNavigationBar: NavigationBar(
        selectedIndex: _index,
        onDestinationSelected: (i) => setState(() => _index = i),
        destinations: const [
          NavigationDestination(
            icon: Icon(Icons.verified_outlined),
            selectedIcon: Icon(Icons.verified),
            label: 'Verifikasi',
          ),
          NavigationDestination(
            icon: Icon(Icons.people_outline),
            selectedIcon: Icon(Icons.people),
            label: 'Pemilik',
          ),
          NavigationDestination(
            icon: Icon(Icons.history_outlined),
            selectedIcon: Icon(Icons.history),
            label: 'Riwayat',
          ),
        ],
      ),
    );
  }
}
