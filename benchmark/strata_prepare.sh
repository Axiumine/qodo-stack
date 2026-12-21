#!/usr/bin/env bash
# One-off, WITH internet (serve.sh net): make the Strata run config of one model out of files that are already on
# $BENCH_MODELS, so Strata downloads nothing big into its own data folder. Uses no GPU.
#   strata_prepare.sh <model>      <model>: qwen4-balanced | flashnext-iq2xs | flashnext-iq4xs
# qwen4-balanced : the pack files (downloaded by download-engines.sh) are linked into Strata's model folder.
# flashnext-*    : Strata's "unsloth" family reads the SAME Unsloth GGUF shards llama.cpp uses (--gguf-dir) and builds its
#                  own expert pack from them (extra disk: about the size of the experts; takes a while, CPU and disk only).
# The run config lands in $ENGINES/strata/install/strata-<tag>.json; run_strata.sh points at it.
set -euo pipefail
cd "$(dirname "$0")"
. ./engines_common.sh
key=${1:?model: qwen4-balanced | flashnext-iq2xs | flashnext-iq4xs}
STRATA=$ENGINES/strata/bin/strata
DATA=$ENGINES/strata/data
COMMON=(--data-dir "$DATA" --models-dir "$DATA/models" --context "$CONTEXT" --port 8082 --ple q4 --mtp on --vision no --no-browser --yes --no-start)
strata_net() {   # run strata with internet, as the engine user, in the sandbox
  ./serve.sh net strata-prep env STRATA_DATA_DIR="$DATA" STRATA_COMPONENTS_DIR="$ENGINES/strata/components" "$STRATA" "$@"
}

case "$key" in
  qwen4-balanced)
    src=$HFREPOS/strata-engine--Qwen4-35B-A3B-Strata
    for f in Qwen4-35B-A3B-Balanced.strata Qwen4-35B-A3B-PLE-Q4.gguf Qwen4-35B-A3B-MTP.strata Qwen4-35B-A3B-Vision.strata; do
      [ -f "$src/$f" ] || { echo "not downloaded yet: $src/$f" >&2; exit 1; }
    done
    # a real folder holding symlinks: Strata writes its *.done check marks beside the files, and $BENCH_MODELS is read-only for the engine user
    sudo -n -u "$BENCH_ENGINE_USER" bash -c 'set -e; d="$1/models/qwen4-35b-a3b"; mkdir -p "$d"; for f in "$2"/Qwen4-35B-A3B-*.strata "$2"/Qwen4-35B-A3B-PLE-Q4.gguf; do ln -sfn "$f" "$d/$(basename "$f")"; done; ln -sfn "$2/tokenizer" "$d/tokenizer"' _ "$DATA" "$src"
    strata_net install -- --family qwen4-35b-a3b --model Balanced "${COMMON[@]}"
    ;;
  flashnext-iq2xs|flashnext-iq4xs)
    quant=UD-IQ2_XS; [ "$key" = flashnext-iq4xs ] && quant=UD-IQ4_XS-v31
    dir=$HFREPOS/unsloth--Qwen3.8-Flash-Next-GGUF/${quant%-v31}
    [ -d "$dir" ] || { echo "not downloaded yet: $dir" >&2; exit 1; }
    strata_net install -- --family unsloth --model "$quant" --gguf-dir "$dir" "${COMMON[@]}"
    ;;
  *) echo "unknown model '$key'" >&2; exit 2 ;;
esac
sudo -n -u "$BENCH_ENGINE_USER" ls -la "$ENGINES/strata/install" | grep -E 'strata-.*\.json' || true
