# ProxMenux 中文语言包一键安装包（CLI 菜单 + Monitor 仪表盘）

给 [ProxMenux](https://github.com/MacRimi/ProxMenux) 加上简体中文：CLI 终端菜单 + Monitor 仪表盘（AppImage）全量中文化，并带**升级自愈**——ProxMenux 升级重建后，中文补丁会自动恢复。

## 功能

- **CLI 菜单**：新增 `lang/zh.json`（约 2,851 条已译，核心菜单全中文），语言选择菜单加入「中文（简体）」，选择存于 `/usr/local/share/proxmenux/config.json` 的 `.language`。
- **Monitor 仪表盘**：新增 `messages/zh/common.json`（约 6,520 条已译），注入中文 catalog、语言下拉、通知语言白名单；首次打开自动把界面语言切到中文。
- **升级自愈**：注册 cron 每 15 分钟幂等校验并恢复中文补丁；重跑安装器同样幂等，不会重复改动。

## 在 PVE 上使用

把本仓库下载到 PVE（任选其一）：

```bash
# 方式一：git clone
git clone https://github.com/dragonff/ProxMenux-Chinese-Language-Pack.git
cd ProxMenux-Chinese-Language-Pack

# 方式二：没有 git 时直接下 zip
curl -L -o zh.zip https://github.com/dragonff/ProxMenux-Chinese-Language-Pack/archive/refs/heads/main.zip
unzip zh.zip && cd ProxMenux-Chinese-Language-Pack-main
```

然后以 root 一键安装：

```bash
sudo bash install.sh
# 或
sudo python3 install.py
```

常用参数：

```bash
sudo bash install.sh --status        # 查看当前中文状态
sudo bash install.sh --uninstall     # 卸载中文，恢复原版（从 .bak-zh-* 备份还原）
sudo bash install.sh --no-cron       # 安装但不注册自愈 cron
sudo bash install.sh --skip-service  # 不重启 Monitor 服务
```

## 目录结构

```
install.py                 核心安装器（路径探测 / 备份 / 回滚 / cron / chunk 注入）
install.sh                 shell 便捷入口
lang/zh.json               CLI 中文语言包
messages/zh/common.json    Monitor 中文语言包
src/restore.py             自愈脚本（由 cron 调用）
```

## 工作原理

安装器会动态探测 ProxMenux 的原生安装布局（`/usr/local/share/proxmenux`）与 beta 布局，对每个改动文件先备份为 `.bak-zh-<时间戳>`，再写入中文内容：

- CLI：`lang/zh.json` 落盘 + `config.json` 设置 `.language=zh` + 安装脚本语言菜单加 `zh`。
- Monitor：把中文 catalog 注入 `_next/static/chunks/*.js`（动态发现 chunk 文件），语言下拉 chunk 加中文项，HTML 入口注入一次性语言迁移脚本。
- 自愈：`src/restore.py` 复制到 `/root/.local/share/proxmenux-zh/`，并注册 `*/15 * * * *` cron；即使升级重建后丢失补丁，也会在 15 分钟内恢复。

## 卸载

`--uninstall` 会删除中文语言包、自愈 store 与 cron，并从 `.bak-zh-*` 备份还原被改动的文件。

## 许可

语言包基于 ProxMenux（MIT）翻译，随本项目一同以 MIT 提供。
