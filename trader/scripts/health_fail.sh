#!/bin/bash
# OnFailure alarm betigi (docs/operasyon/saglik-spec.md 8.4). Kullanim: health_fail.sh <basarisiz-birim>
# Yalniz yerel system journal'a kritik hata yazar; alarm zincirine ikinci hata eklemez.
unit="${1:-bilinmeyen}"
unit="${unit//[^A-Za-z0-9@._:-]/_}"
logger -t trader-health-fail -p daemon.crit "birim basarisiz: ${unit}" 2>/dev/null || echo "birim basarisiz: ${unit}" >&2
exit 0
