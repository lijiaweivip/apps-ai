# 本机人物发布

## 开始前

目录名格式为 `英文或拼音小写短名-perspective`，只用英文字母、数字和单连字符，合计不超过 64 个字符。先查 `~/.agents/人物资料库/index.json` 和人物姓名的别名，已有同一人物时继续用原 ID。仅推荐、查询或试读已有资料时直接读取即可。

两个应用共用下列脚本。需要 macOS、系统 Ruby 的 YAML 解析器及 Python 3.9 或更新版本。命令中的目录和编号换成实际值。无需启用后台服务或自行创建软链接。

```bash
python3 -B "$HOME/.agents/skills/nuwa-skill/scripts/person_library.py" prepare li-ming-perspective
```

- 更新已有角色时，在技能名后加 `--update`。它先复制当前版本。快速档加 `--quick`，深度档加 `--deep`，重蒸加 `--update --deep`。选择多模态深度蒸馏时改用 `--multimodal`，重蒸加 `--update --multimodal`。见[多模态指南](multimodal.md)。实际执行一次 prepare 即可。
- 记下 JSON 中的 token 和 draft。draft 是人物包的完整绝对路径。后续读写、质检及各调研任务都用这个路径。草稿位于 `~/.agents/人物资料库/drafts/<token>/<技能名>/`。恢复中断的任务时先核对该编号、目录和相邻的 job.json，不要另起同名角色。
- 用户要求仅在其它位置交付、预览、仅讨论或停止时，不执行正式发布。若本机系统要求工作区外写入权限，按当前平台的授权机制办理，拒绝或不可写时保留草稿，不用另一目录冒充共享库。

## 发布的输入

- 草稿根下的 SKILL.md 必须有 YAML 标头，name 与目录名完全一致，description 为非空字符串。建议按人物模板使用多行标量。正文使用 `# 姓名 · 思维操作系统`、独立行 `擅长领域：产品、组织`、`### 模型1: 名称` 和真实的 `调研时间：YYYY-MM-DD`。
- 调研文件放在 `references/research/` 下。标准和深度档按 Phase 0.5 的六个文件名，快速档至少完成前三个。真实信息有限时标明缺口与依据，不创建空白或虚构材料。按 [来源核验与视频归档](evidence.md) 登记 `references/evidence.json` 并生成来源笔记与档案页。原件及笔记位于 `references/sources/`。人物包内不要嵌套其他 SKILL.md、软链接或特殊文件。
- 做过保真度独立评测时按 [评分卡](fidelity-scorecard.md) 写入 FIDELITY.md，保留实际测试日期。普通质检通过数不能换算成保真度。旧档可显示未评分。深度发布须有同轮清单、正式新答卷和五行百分制评分表，总分和等级必须一致。

## 完稿后自动执行

将 TOKEN 换成实际 20 位十六进制草稿编号。可先在 publish 命令末尾加 `--dry-run` 预检，预检不会完成正式发布。

```bash
python3 -B "$HOME/.agents/skills/nuwa-skill/scripts/person_library.py" publish TOKEN
python3 -B "$HOME/.agents/skills/nuwa-skill/scripts/person_library.py" check
```

- 发布后共享实体目录位于 `~/.agents/skills/<技能名>/`，WorkBuddy 入口为 `~/.workbuddy/skills/<技能名>`。更新时系统交换目录并保留原有入口，旧版目录见返回值 prior。历史版本只在本机的资料库 history 子目录中保留。
- 成功提交后查看 `workbuddy_notice`。新建入口返回 `link_created`，更新时只触碰本人物链接本身的时间戳，返回 `link_touched`，提醒客户端重新读取简介。该值不证明界面已更新。若返回 `check_description`，核对新任务的技能列表和正文。若返回 `check_entry`，运行只读 `check` 核查入口是否又发生变化。不要为刷新简介重复发布、重建链接或切换启用状态。
- 命令成功时检查 ok、samefile、本次人物的 id 和索引条目。check 只读核对两端路径、链接和索引数据。它不修改应用的启用开关。若已有会话缓存列表，可在新任务中核对 Codex 的 `$技能名` 及 WorkBuddy 的 `/技能名`。有实际交互结果才报告对话验证通过。
- 遇到同名实体、异向链接、断链、同名人物或并行修改的冲突，不删除、不覆盖。先核对目标与变化，必要时从最新版本重新准备增量草稿后合并。若先前发布已成功，不重复发布同一编号。若仅 check 因其他条目异常失败，单独报告该条目，不影响已确认成功的人物。
- 资料库入口为 `~/.agents/人物资料库/index.html`，同处有 index.json 与 人物索引.md。索引按本地素材文件计数，不等于独立信息源数量。若用户要求单独刷新，执行脚本的 `index` 后再执行 `check`。刷新只重建索引，不改人物、不添加其它入口。

新档增加 evidence 字段，按场次或文献统计已核来源、媒体、文件性质和资料覆盖警示。老档没有可靠分类时保留原数，未分类项显示横线。不要把视频入口说成视频已下载。

多模态档更新增加 [跨场景实测](cross-scene.md)。运行 scene_review.py build 后再试发布。索引按有无实测数据展示语音与盲测入口，既有其他人物不补分。已有此记录的人物若改动正文，先重新实测，不能转用旧答卷。
