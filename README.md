# pr-agent — Otonom Kod İnceleme ve PR Düzeltme Ajanı

PR dalındaki testleri çalıştırır, hatayı bulur, kaynak kodu düzeltir.

## Durum
- [x] Adım 1: Ajan çekirdeği (manuel `tool_use` döngüsü, yerel araçlar)
- [x] Adım 2: Docker sandbox (ağ yok, salt-okunur kök, CPU/bellek/süre limiti)
- [x] Adım 3: GitHub App + webhook (imza doğrulama, kurulum token'ı)
- [x] Adım 4: Commit/push + PR yorumu (fork PR'larında sadece diff yorumu)
- [ ] Adım 5: Kuyruk, limitler, fork kuralı

## Çalıştırma
```bash
uv sync
docker build -t pr-agent-sandbox sandbox
uv run pytest                      # API çağrısı yapmayan testler
export ANTHROPIC_API_KEY=...
# Colima sadece $HOME'u paylaşır; /tmp kullanma.
rm -rf ~/.cache/pr-agent-demo && cp -r examples/demo_repo ~/.cache/pr-agent-demo
uv run python -m pr_agent ~/.cache/pr-agent-demo
```

## Akış
```
GitHub ──webhook──▶ server.py (imza kontrolü, filtre) ──arka plan──▶ pipeline.py
   ▲                                                                  │
   │  yorum + push                     klon → DockerSandbox → agent.py (Claude döngüsü)
   └──────────────────────────────────────────────────────────────────┘
```

Korkuluklar:
- Botun kendi push'u yeni bir çalıştırma başlatmaz (döngü koruması).
- Fork PR'larına push yapılmaz; önerilen değişiklik yorum olarak yazılır.
- Token klonun `.git/config` dosyasında kalmaz ve hata mesajlarında gizlenir.

## Webhook sunucusu (gerçek GitHub App ile)
1. GitHub → Settings → Developer settings → GitHub Apps → New.
   - İzinler: Contents (read & write), Pull requests (read & write).
   - Olaylar: Pull request.
   - Private key indir (`*.pem`, git'e girmez).
2. Ortam değişkenleri:
   ```bash
   export GITHUB_APP_ID=...
   export GITHUB_PRIVATE_KEY_PATH=~/keys/pr-agent.pem
   export GITHUB_WEBHOOK_SECRET=...
   export GITHUB_BOT_LOGIN='uygulama-adi[bot]'
   export ANTHROPIC_API_KEY=...
   ```
3. Sunucuyu başlat ve webhook'u yerelde al:
   ```bash
   uv run uvicorn pr_agent.server:app_from_env --factory --port 8000
   npx smee-client --url https://smee.io/<kanal> --target http://localhost:8000/webhook
   ```
