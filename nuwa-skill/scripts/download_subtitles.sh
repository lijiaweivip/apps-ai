#!/bin/bash
# 仅获取用户有权存档的公开字幕，永不下载视频。未获准保存全文的公开字幕改用 --timing-only。
set -euo pipefail
url="${1:-}"
dir="${2:-.}"
case "$url" in
  https://www.youtube.com/*|https://youtu.be/*|https://youtube.com/*|https://m.youtube.com/*) ;;
  *) echo "请输入一个公开视频页的 HTTPS 地址。字幕直链用 srt_to_transcript.py" >&2; exit 2 ;;
esac
command -v yt-dlp >/dev/null || { echo "未安装 yt-dlp，改查发布方字幕或文字稿" >&2; exit 2; }
mkdir -p "$dir"
tmpdir=$(mktemp -d "$dir/captions.XXXXXXXX")
for mode in --write-subs --write-auto-subs; do
  for langs in 'zh-Hans,zh-Hant,zh,zh-CN,zh-TW' 'en,en-US,en-GB,en-orig'; do
    if yt-dlp --ignore-config --no-playlist --skip-download --retries 1 --socket-timeout 15 --no-overwrites --no-mtime "$mode" --sub-langs "$langs" --sub-format "vtt/srt" -o "$tmpdir/%(id)s.%(ext)s" -- "$url"; then
      for f in "$tmpdir"/*.vtt "$tmpdir"/*.srt; do
        if [[ -s "$f" ]] && grep -q -- '-->' "$f"; then
          printf '%s %s\n' "$mode" "$f"
          exit 0
        fi
      done
    fi
  done
done
rmdir "$tmpdir" 2>/dev/null || true
echo "未取得可用字幕，改查发布方文字稿并记录缺口" >&2
exit 1
