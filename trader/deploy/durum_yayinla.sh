#!/usr/bin/env bash
# Canli durum yayini (CT'nin canli-durum duzeninden uyarlandi; kullanicinin kendi kodu): sunucu 5 dakikada bir ozet verisini
# repo icindeki AYRI bir dala (canli-durum, klasor ml/) yazar; orkestrator ve gelistirici Telegram iletimine gerek kalmadan okur.
# Icerik IZIN LISTESIYLE sinirli: mutabakat (acik/kapanan islemler, kasa),
# motor durum dosyasi (acik pozisyonlar, kasa) ve pano anlik goruntusu. Anahtar, ortam dosyasi,
# defter (sqlite) ya da kisisel veri YAYIMLANMAZ.
# Kimlik: yalniz sunucudaki SSH deploy anahtari ($HOME/.ssh/id_ed25519; repoda ve ortam dosyalarinda sir YOK). Anahtar yoksa
# sessizce atlanir (cikis 0): kullanici kurulum adimlarini yapana kadar uyari uretmez. Yalniz canli-durum dalina yazar.
# KIPLER (zamanlayici 5 dakikada bir calisir): TAM = tum dosyalar (saatte bir: son TAM yayindan 55 dk gectiyse ya da DURUM_TAM=1);
# HIZLI = yalniz pano.html + durum.json + uretim.txt (digerleri uzaktaki son halinden aynen korunur). Dal sinirsiz buyumesin diye bir onceki HIZLI
# commit yerine yenisi konur (zorla-itme, --force-with-lease): gecmiste saatte en cok bir commit kalir. Son TAM yayin zamani $HOME/son_tam dosyasinda.
# (Zorla-itme reddedilirse HIZLI tur ust uste commit'e doner; yayin kesilmez, dal o saat icin buyur.)
# Istege bagli: DURUM_TAM (1: bu turu TAM yap), DURUM_TAM_ARALIK_S (varsayilan 3300), TRADER_DIR, TRADER_PY, DURUM_REPO (varsayilan GitHub SSH adresi), DURUM_DALI (yalniz canli-durum),
# DURUM_ANAHTAR (anahtar yolu), DURUM_YEREL=1 (test: anahtarsiz yerel depo).
set -euo pipefail
dal="${DURUM_DALI:-canli-durum}"
case "$dal" in canli-durum) ;; *) echo "HATA: yalniz canli-durum dalina yazilir (verilen: $dal)" >&2; exit 1 ;; esac
betik_dizin="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
trader_dir="${TRADER_DIR:-$(cd "$betik_dizin/.." && pwd)}"
py="${TRADER_PY:-$trader_dir/.venv/bin/python}"
repo="${DURUM_REPO:-git@github.com:sselimgenc-oss/SG-ML-Otonom.git}"
anahtar="${DURUM_ANAHTAR:-${HOME:-/nonexistent}/.ssh/id_ed25519}"
if [ "${DURUM_YEREL:-0}" != "1" ]; then
  if [ ! -s "$anahtar" ]; then
    echo "durum-yayin: deploy anahtari yok ($anahtar); atlandi (kurulum: docs/sunucu-kurulum.md 'Canli durum dali')"
    exit 0
  fi
  anahtar_dizin="$(dirname "$anahtar")"
  GIT_SSH_COMMAND="ssh -i $anahtar -o IdentitiesOnly=yes -o BatchMode=yes -o StrictHostKeyChecking=yes -o UserKnownHostsFile=$anahtar_dizin/known_hosts"
  export GIT_SSH_COMMAND
fi
gecici="$(mktemp -d)"
trap 'rm -rf "$gecici"' EXIT
cikti="$gecici/ml"
mkdir -p "$cikti"
cd "$trader_dir"
uyari() { echo "UYARI: $1 $(date -u +%FT%TZ); yayin devam ediyor" >&2; }
# Kip: TAM saatte bir (son TAM yayindan 55 dk gectiyse), aradaki 5 dk'lik turlar HIZLI
son_tam="${HOME:-/nonexistent}/son_tam"
tam=1
if [ "${DURUM_TAM:-0}" != "1" ] && [ -r "$son_tam" ]; then
  son="$(cat "$son_tam" 2>/dev/null || echo 0)"
  case "$son" in ''|*[!0-9]*) son=0 ;; esac            # okunamayan isaret -> TAM
  simdi_s="$(date +%s)"
  if [ "$((simdi_s - son))" -ge 0 ] && [ "$((simdi_s - son))" -lt "${DURUM_TAM_ARALIK_S:-3300}" ]; then tam=0; fi
fi
# 1) Uretilen dosyalar (pano yayiniyla ayni komutlar). Biri basarisizsa yalniz uyari; o dosya bu turda olmaz.
PYTHONPATH="$trader_dir/src" "$py" -m trader_panel --config "$trader_dir/config/panel.json" snapshot --out "$cikti/pano.html" >/dev/null || uyari "pano.html uretilemedi"
if [ "$tam" -eq 1 ]; then
  # 2) Hazir dosyalar (izin listesi; baska hicbir sey kopyalanmaz)
  for f in mutabakat_v1.json mutabakat.md; do
    if [ -s "$trader_dir/var/durum/$f" ]; then cp "$trader_dir/var/durum/$f" "$cikti/$f"; fi
  done
fi
if [ -s "$trader_dir/var/learner/status.json" ]; then cp "$trader_dir/var/learner/status.json" "$cikti/durum.json"; fi
# commit yerine yenisi konur (zorla-itme, --force-with-lease): gecmiste saatte en cok bir commit kalir. Son TAM yayin zamani $HOME/son_tam dosyasinda.
# (Zorla-itme reddedilirse HIZLI tur ust uste commit'e doner; yayin kesilmez, dal o saat icin buyur.)
# Istege bagli: DURUM_TAM (1: bu turu TAM yap), DURUM_TAM_ARALIK_S (varsayilan 3300), TRADER_DIR, TRADER_PY, DURUM_REPO (varsayilan GitHub SSH adresi), DURUM_DALI (yalniz canli-durum),
# DURUM_ANAHTAR (anahtar yolu), DURUM_YEREL=1 (test: anahtarsiz yerel depo).
set -euo pipefail
dal="${DURUM_DALI:-canli-durum}"
case "$dal" in canli-durum) ;; *) echo "HATA: yalniz canli-durum dalina yazilir (verilen: $dal)" >&2; exit 1 ;; esac
betik_dizin="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
trader_dir="${TRADER_DIR:-$(cd "$betik_dizin/.." && pwd)}"
py="${TRADER_PY:-$trader_dir/.venv/bin/python}"
repo="${DURUM_REPO:-git@github.com:sselimgenc-oss/SG-ML-Otonom.git}"
anahtar="${DURUM_ANAHTAR:-${HOME:-/nonexistent}/.ssh/id_ed25519}"
if [ "${DURUM_YEREL:-0}" != "1" ]; then
  if [ ! -s "$anahtar" ]; then
    echo "durum-yayin: deploy anahtari yok ($anahtar); atlandi (kurulum: docs/sunucu-kurulum.md 'Canli durum dali')"
    exit 0
  fi
  anahtar_dizin="$(dirname "$anahtar")"
  GIT_SSH_COMMAND="ssh -i $anahtar -o IdentitiesOnly=yes -o BatchMode=yes -o StrictHostKeyChecking=yes -o UserKnownHostsFile=$anahtar_dizin/known_hosts"
  export GIT_SSH_COMMAND
fi
gecici="$(mktemp -d)"
trap 'rm -rf "$gecici"' EXIT
cikti="$gecici/ml"
mkdir -p "$cikti"
cd "$trader_dir"
uyari() { echo "UYARI: $1 $(date -u +%FT%TZ); yayin devam ediyor" >&2; }
# Kip: TAM saatte bir (son TAM yayindan 55 dk gectiyse), aradaki 5 dk'lik turlar HIZLI
son_tam="${HOME:-/nonexistent}/son_tam"
tam=1
if [ "${DURUM_TAM:-0}" != "1" ] && [ -r "$son_tam" ]; then
  son="$(cat "$son_tam" 2>/dev/null || echo 0)"
  case "$son" in ''|*[!0-9]*) son=0 ;; esac            # okunamayan isaret -> TAM
  simdi_s="$(date +%s)"
  if [ "$((simdi_s - son))" -ge 0 ] && [ "$((simdi_s - son))" -lt "${DURUM_TAM_ARALIK_S:-3300}" ]; then tam=0; fi
fi
# 1) Uretilen dosyalar (pano yayiniyla ayni komutlar). Biri basarisizsa yalniz uyari; o dosya bu turda olmaz.
PYTHONPATH="$trader_dir/src" "$py" -m trader_panel --config "$trader_dir/config/panel.json" snapshot --out "$cikti/pano.html" >/dev/null || uyari "pano.html uretilemedi"
if [ "$tam" -eq 1 ]; then
  # 2) Hazir dosyalar (izin listesi; baska hicbir sey kopyalanmaz)
  for f in mutabakat_v1.json mutabakat.md; do
    if [ -s "$trader_dir/var/durum/$f" ]; then cp "$trader_dir/var/durum/$f" "$cikti/$f"; fi
  done
fi
if [ -s "$trader_dir/var/learner/status.json" ]; then cp "$trader_dir/var/learner/status.json" "$cikti/durum.json"; fi
if [ "$tam" -eq 1 ]; then
  # Model paketleri (yalniz ad/boyut/zaman; icerik yok) ve gece egitimi ozet satirlari: M1/filtre paketi var mi, ne zaman uretildi
  if [ -d "$trader_dir/var/learner/models" ]; then
    TZ=UTC find "$trader_dir/var/learner/models" -type f -name '*.json' -printf '%TY-%Tm-%Td %TH:%TM UTC  %8s  %P\n' 2>/dev/null | sort > "$cikti/model_paketleri.txt" || true
  fi
  if [ -s "$trader_dir/var/learner/paper_models.csv" ]; then tail -n 40 "$trader_dir/var/learner/paper_models.csv" > "$cikti/paper_models_son.csv"; fi
fi
# Bos dosyalari at; hicbir sey yoksa yayimlanacak bir sey yok
find "$cikti" -type f -size 0 -delete
[ -n "$(ls -A "$cikti")" ] || { echo "durum-yayin: yayimlanacak dosya yok"; exit 0; }
# Anahtar/sir sizintisina karsi son kapı: bilinen sir kaliplari gorulurse YAYIMLAMA
if grep -rIlE '(TELEGRAM_BOT_TOKEN|CLOUDFLARE_API_TOKEN|ANTHROPIC_API_KEY|BEGIN [A-Z ]*PRIVATE KEY|[0-9]{8,10}:AA[0-9A-Za-z_-]{30,})' "$cikti" >/dev/null 2>&1; then
  echo "HATA: yayim dosyalarinda sir kalibi goruldu; yayimlanmadi" >&2
  exit 1
fi
date -u +%FT%TZ > "$cikti/uretim.txt"
if [ "$tam" -eq 1 ]; then kip_ad="durum"; else kip_ad="hizli"; fi
# 3) Git: gecici depo, yalniz canli-durum dalinin ucu (sig klon, 2 commit); ilk kez ise yetim dal
depo="$gecici/depo"
git_hazirla() { # depoyu sifirdan kurar; $tip = uzaktaki dal ucu ('' ise dal yok)
  rm -rf "$depo"
  git init -q "$depo" || return 1
  git -C "$depo" config user.name 'trader-sunucu'
  git -C "$depo" config user.email 'trader-sunucu@users.noreply.github.com'
  git -C "$depo" remote add origin "$repo" || return 1
  tip=""
  if git -C "$depo" ls-remote --exit-code --heads origin "$dal" >/dev/null; then
    git -C "$depo" fetch -q --depth 2 origin "$dal" || return 1
    git -C "$depo" checkout -q -B "$dal" FETCH_HEAD || return 1
    tip="$(git -C "$depo" rev-parse HEAD)"
  else
    durum=$?
    if [ "$durum" -ne 2 ]; then echo "HATA: uzak depoya ulasilamadi (ls-remote $durum)" >&2; return "$durum"; fi
    git -C "$depo" checkout -q --orphan "$dal" || return 1
  fi
}
git_yayinla() {
  git_hazirla || return $?
  yerine=0
  if [ "${amend_olmaz:-0}" -eq 0 ] && [ -n "$tip" ] && [[ "$(git -C "$depo" log -1 --format=%s)" == "ml: hizli "* ]] && git -C "$depo" rev-parse -q --verify "HEAD~1" >/dev/null; then
    git -C "$depo" reset -q --soft "HEAD~1" || return 1       # bir onceki HIZLI commit yerine yenisi konur: dal sinirsiz buymez
    yerine=1
  fi
  if [ "$tam" -eq 1 ]; then rm -rf "$depo/ml"; fi
  mkdir -p "$depo/ml" || return 1
  cp -r "$cikti"/. "$depo/ml/" || return 1      # kopya hatasi: yarim/silinmis dosya yayimlanmaz
  git -C "$depo" add -A ml || return 1
  if [ "$yerine" -eq 0 ] && git -C "$depo" diff --cached --quiet; then echo "durum-yayin: degisiklik yok"; return 0; fi
  git -C "$depo" commit -q -m "ml: ${kip_ad} $(cat "$cikti/uretim.txt")" || return 1   # commit olmazsa HEAD~1 zorla itilmez
  if [ "$yerine" -eq 1 ]; then
    # zorla-itme reddedilirse (dal korumali) bir sonraki denemede yerine koymadan, ust uste commit olarak yayimlanir (yayin kesilmez)
    git -C "$depo" push -q --force-with-lease="refs/heads/$dal:$tip" origin "HEAD:refs/heads/$dal" || { amend_olmaz=1; return 1; }
  else
    git -C "$depo" push -q origin "HEAD:refs/heads/$dal"
  fi
}
for deneme in 1 2 3; do
  if git_yayinla; then
    if [ "$tam" -eq 1 ]; then mkdir -p "$(dirname "$son_tam")" 2>/dev/null && date +%s > "$son_tam" 2>/dev/null || true; fi
    echo "durum-yayin: yayimlandi ($kip_ad) $(cat "$cikti/uretim.txt")"
    exit 0
  fi
  [ "$deneme" -lt 3 ] || break
  sleep $((deneme * 5))
done
echo "HATA: canli-durum dalina gonderilemedi $(date -u +%FT%TZ)" >&2
exit 1
