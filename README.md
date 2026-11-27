# pr-agent: otonom PR inceleme ve düzeltme ajanı

![tests](https://github.com/suleozzeybek/pr-agent/actions/workflows/test.yml/badge.svg)

Bir pull request açılınca veya güncellenince çalışan bir GitHub App. PR dalını izole bir Docker container'ına klonlar. Bir Claude ajanı testleri çalıştırır, hatanın kök nedenini bulur ve kaynak kodu düzeltir. Sonra düzeltmeyi PR'a push eder ve bir özet yorumu yazar.

Projenin amacı: **bir ajanın araç kullanımını (dosya düzenleme, terminal komutu, git) güvenli ve otonom olarak yönetmek.**

## Nasıl çalışır

```
GitHub ──webhook──▶ server.py ──▶ jobqueue.py ──▶ pipeline.py
  ▲                 imza           tek worker,      │
  │                 kontrolü,      PR başına        ├─ PR dalını klonla (gitops.py)
  │                 filtreler      birleştirme      ├─ container başlat (sandbox.py)
  │                                                 ├─ ajan döngüsü (agent.py + tools.py)
  └──────── düzeltmeyi push et + PR yorumu ◀────────┘
```

1. `server.py` `X-Hub-Signature-256` imzasını kontrol eder. Yeni veya güncellenmiş PR dışındaki olayları atlar. Botun kendi push'larını da atlar. Hemen `202` döner.
2. `jobqueue.py` aynı anda tek iş çalıştırır. Bir PR kuyrukta beklerken yeni push gelirse sadece en son push işlenir.
3. `pipeline.py` dalı klonlar, sandbox'ı başlatır ve ajanı çalıştırır. Ajan kodu düzelttiyse bir commit push eder. Sonra PR'a yorum yazar.
4. `agent.py` elle yazılmış bir Claude `tool_use` döngüsüdür. Ajanın beş aracı var: `list_files`, `read_file`, `edit_file`, `run_command` ve `finish`.

## Tasarım kararları

| Karar | Neden |
|---|---|
| Hazır framework yerine elle yazılmış ajan döngüsü | Her araç çağrısı, sonucu ve durma koşulu üzerinde tam kontrol. Paralel araç sonuçları tek mesajda geri gider. |
| Komutlar Docker'da çalışır: ağ yok, kök dosya sistemi salt-okunur, CPU/bellek/süreç/süre limiti var, tüm Linux yetkileri kapalı | PR kodu güvenilmez koddur ve ajan bu kodu çalıştırır. |
| Dosya okuma ve düzenleme host'ta yol kontrolüyle yapılır | Sadece kod çalıştırmanın izole olması gerekir. Böylece araçlar basit kalır. |
| Ajan test dosyalarını düzenleyemez | Yoksa testleri zayıflatarak "geçirebilir". |
| Token `.git/config` dosyasında tutulmaz ve hata mesajlarında gizlenir | Repo sandbox'a bağlıdır, bu yüzden ajan `.git/config` dosyasını okuyabilir. Token sadece push anında kullanılır. |
| Fork PR'larına push yapılmaz; yorum önerilen diff'i gösterir | Kurulum token'ı fork'lara yazamaz. Fork dalını değiştirmek de bize düşmez. |
| Bot kendi push'larını atlar | Yoksa her düzeltme yeni bir çalıştırma başlatır (sonsuz döngü). |
| Limitler: 25 tur, 1.5M token, komut başına 120 sn; prompt caching açık | Ajan takılsa bile maliyet ve süre sınırlı kalır. |
| Hatalar PR'a yorum olarak yazılır | PR sahibi çalıştırmanın neden başarısız olduğunu görür. Hata sadece sunucu logunda kalmaz. |

## Proje yapısı

```
src/pr_agent/
  agent.py     Claude tool_use döngüsü, limitler, ret (refusal) yönetimi
  tools.py     ajan araçları, yol kontrolü, komut izin listesi
  sandbox.py   her çalıştırma için bir Docker container
  gitops.py    klon / diff / commit / push, token gizleme
  github.py    webhook imzası, GitHub App token'ı, PR yorumları
  pipeline.py  bir PR olayının baştan sona işlenmesi
  jobqueue.py  PR başına birleştiren tek worker'lı kuyruk
  server.py    FastAPI webhook endpoint'i
sandbox/Dockerfile       sandbox imajı (Python, pytest, ruff)
examples/demo_repo/      bilerek 2 hata konmuş küçük repo
tests/                   27 test, API anahtarı gerekmez
```

## Testleri çalıştırma

Testler API anahtarı veya GitHub hesabı gerektirmez. Sahte bir Claude istemcisi, taklit edilmiş bir GitHub API'si ve "origin" olarak yerel bir bare git repo kullanır. Sandbox ve uçtan uca testler gerçek Docker kullanır.

```bash
uv sync
docker build -t pr-agent-sandbox sandbox
uv run pytest
```

macOS'ta Colima kullanıyorsan Docker sadece `$HOME` altındaki klasörleri görür. Testler bunu dikkate alır.

## GitHub ile çalıştırma

1. Bir GitHub App oluştur: Settings → Developer settings → GitHub Apps → New.
   - İzinler: Contents (read & write), Pull requests (read & write).
   - Olaylar: Pull request.
   - Bir private key indir (`*.pem`; git bu dosyayı yok sayar).
2. Ortam değişkenlerini ayarla:
   ```bash
   export GITHUB_APP_ID=...
   export GITHUB_PRIVATE_KEY_PATH=~/keys/pr-agent.pem
   export GITHUB_WEBHOOK_SECRET=...
   export GITHUB_BOT_LOGIN='uygulama-adin[bot]'
   export ANTHROPIC_API_KEY=...
   ```
3. Sunucuyu başlat ve webhook'ları ona yönlendir:
   ```bash
   uv run uvicorn pr_agent.server:app_from_env --factory --port 8000
   npx smee-client --url https://smee.io/<kanal> --target http://localhost:8000/webhook
   ```

Ajanı sadece yerel bir klasörde çalıştırmak için:

```bash
cp -r examples/demo_repo ~/.cache/pr-agent-demo
uv run python -m pr_agent ~/.cache/pr-agent-demo
```

## Sınırlar ve sonraki adımlar

- Henüz gerçek bir GitHub App ve gerçek Claude API ile çalıştırılmadı. Tüm testler sahte istemciler kullanır.
- Kuyruk bellekte tutulur. Sunucu yeniden başlarsa bekleyen işler kaybolur (sonraki adım: Redis/RQ).
- Sandbox imajı sadece Python projelerini destekler.
- Ajan düşen testleri düzeltir. Henüz satır bazlı inceleme yorumu yazmaz.
