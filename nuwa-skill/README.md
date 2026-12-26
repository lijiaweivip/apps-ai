# 女娲 · Codex 与 WorkBuddy 共享版

本目录是 [花叔的 nuwa-skill](https://github.com/alchaincyf/nuwa-skill) 的独立增强版，上游版本标记为 1.0.6，本地修订号为 `shared-library-4`。保留上游 [MIT 许可与版权声明](LICENSE)。[社区索引](COMMUNITY.md) 与 [贡献指南](CONTRIBUTING.md) 沿用上游内容，其中的维护规则指向原项目。

女娲将公开资料或获授权素材整理成人物视角技能，记录来源、可验证的判断和推演边界。Codex 与 WorkBuddy 在同一台 Mac 上共用一份技能及本地人物资料库。生成内容属于模拟，不能当作人物原话或本人认可。

## 增强功能

- [双端共享](references/local-library.md) · 在独立草稿中编辑，发布前预检，更新时保留旧版，并为人物建立可搜索的本机索引。
- [来源核验](references/evidence.md) · 区分原件、来源笔记和待查线索，同场不同剪辑分别定位，按事件去重。
- [音画分析](references/multimodal.md) · 先综合调研，再查独立录音，按说话人选取关键段落，记录连续帧、语速、基频和能量的观察范围。
- [跨场景盲测](references/cross-scene.md) · 让目标人物与三位对照人物回答相同问题，用两种随机顺序匿名评审，并以留出的历史材料检验判断。分别报告原制评分、匿名识别和退步场景。

## 在 macOS 上安装

共享发布脚本使用 macOS 的原子目录交换、系统 Ruby 的 YAML 解析器和 Python 3.9 或更高版本。实际音画测量另需 FFmpeg 和 NumPy 1.20 或更高版本。字幕工具按需使用 yt-dlp。请先审阅 [SKILL.md](SKILL.md) 和脚本。资料检索、核听及盲测需要相应工具和评审环境，脚本本身负责本地处理与校验。

首次安装可从仓库根目录执行以下命令。已有同名目录或链接时会停止。升级已有安装前请单独备份并比较改动。

```bash
(
  set -eu
  src="$PWD/nuwa-skill"
  shared="$HOME/.agents/skills"
  wb="$HOME/.workbuddy/skills"
  test -f "$src/SKILL.md"
  for dst in "$shared/nuwa-skill" "$wb/nuwa-skill"; do
    if [ -e "$dst" ] || [ -L "$dst" ]; then
      printf '已有安装，请先核对 %s\n' "$dst" >&2
      exit 1
    fi
  done
  mkdir -p "$shared" "$wb"
  mkdir "$shared/nuwa-skill"
  cp -R "$src/." "$shared/nuwa-skill/"
  ln -s "$shared/nuwa-skill" "$wb/nuwa-skill"
  python3 -B "$shared/nuwa-skill/scripts/person_library.py" index
  python3 -B "$wb/nuwa-skill/scripts/person_library.py" check
)
```

`index` 会根据本机已有的人物技能生成或刷新资料库。若检查报告旧人物没有对应入口，请先核对原目录与链接。复制安装后，仓库更新和已安装版本的更新需要分别处理。

## 使用

在能识别本地技能的新会话中调用女娲，例如“女娲，请先列出这位人物的公开资料来源和证据缺口，暂不发布”。需要多模态深度蒸馏时明确指定该档位。命令行新建使用 `prepare 人物ID --multimodal`，更新使用 `prepare 人物ID --update --multimodal`。详见[发布步骤](references/local-library.md)。

## 数据边界

| 内容 | 位置 |
|---|---|
| 通用技能、校验脚本、空白模板与文档 | 本仓库的 `nuwa-skill/` |
| 已安装技能和生成的人物 | 本机 `~/.agents/skills/` |
| 人物索引、草稿与历史 | 本机 `~/.agents/人物资料库/` |

本仓库不含现成人物、私人素材、实际盲测答卷、第三方音视频或本机索引。`publish` 只发布到本机共享库，不会向 GitHub 推送人物或自动同步日后的改动。使用云端模型、联网检索或外部服务前，请确认材料允许提交给相应服务。不要将账号密钥、原始资料或含个人路径的导出物复制进公开仓库。
