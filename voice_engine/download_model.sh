#!/usr/bin/env bash
# Downloads k2-fsa/OmniVoice into voice_engine/models/OmniVoice with resumable plain-HTTPS transfers
# and SHA-256 verification (avoids the Xet transfer hangs seen on this machine).
set -u
REPO="k2-fsa/OmniVoice"
BASE="https://huggingface.co/$REPO/resolve/main"
DEST="$(cd "$(dirname "$0")" && pwd)/models/OmniVoice"
SEED_DIR="${HF_SEED_DIR:-}"   # optional: folder with partial *.incomplete files to resume from
mkdir -p "$DEST/audio_tokenizer"

small=(config.json tokenizer_config.json chat_template.jinja tokenizer.json README.md
       audio_tokenizer/config.json audio_tokenizer/preprocessor_config.json audio_tokenizer/LICENSE audio_tokenizer/README.md)
for f in "${small[@]}"; do
  [ -s "$DEST/$f" ] || curl -fsSL --retry 5 -o "$DEST/$f" "$BASE/$f" || { echo "FAIL $f"; exit 1; }
done
echo "small files OK"

# name|sha256
big=("model.safetensors|730839316de585f4c8298ec0e1712efc10fb19c6fa4e36eb741cb8d51ebcf6aa"
     "audio_tokenizer/model.safetensors|fe7c5e8785e0a05833e1bfc3e002ec7f55af21e306b2e7154a448c1f54ccfb0d")
for entry in "${big[@]}"; do
  f="${entry%%|*}"; sha="${entry##*|}"; out="$DEST/$f"
  if [ -f "$out" ] && [ "$(sha256sum "$out" | cut -d' ' -f1)" = "$sha" ]; then echo "VERIFIED $f (cached)"; continue; fi
  part="$out.part"
  if [ ! -f "$part" ] && [ -n "$SEED_DIR" ]; then
    seed=$(ls -S "$SEED_DIR"/"$sha".*.incomplete 2>/dev/null | head -1)
    [ -n "$seed" ] && cp "$seed" "$part" && echo "seeded $f from partial ($(du -m "$part" | cut -f1) MB)"
  fi
  for attempt in 1 2 3 4 5 6; do
    curl -fL --retry 5 --retry-delay 3 -C - -o "$part" "$BASE/$f" -sS && break
    echo "retry $f ($attempt)"; sleep 3
  done
  got=$(sha256sum "$part" | cut -d' ' -f1)
  if [ "$got" != "$sha" ]; then
    echo "HASH MISMATCH $f - partial was not a clean prefix; re-downloading from scratch"
    rm -f "$part"
    curl -fL --retry 10 --retry-delay 3 -C - -o "$part" "$BASE/$f" -sS
    got=$(sha256sum "$part" | cut -d' ' -f1)
    [ "$got" = "$sha" ] || { echo "FAIL $f hash still wrong"; exit 1; }
  fi
  mv "$part" "$out"; echo "VERIFIED $f"
done
echo "MODEL READY $DEST"
