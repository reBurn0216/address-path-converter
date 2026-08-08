# Address Path Converter

一个轻量、零依赖的命令行工具，用于在 macOS、Windows 盘符路径和 UNC 网络共享路径之间转换等价文件路径。

它只转换路径文本，不检查文件是否存在，也不会复制、移动、重命名或同步文件。因此很适合跨平台团队共享素材盘、NAS、外接硬盘、云盘目录和本地项目目录时使用。

## 功能

- **三种路径格式互转**：macOS (`/Volumes/video/...`)、Windows 盘符 (`Z:\video\...`) 和 UNC (`\\server\share\...`)。
- **支持任意绝对根目录**：不仅限于挂载卷，也可映射本地目录，例如 `/Users/me/Projects/demo` ↔ `C:\Users\me\Projects\demo`。
- **自动判断目标格式**：默认将 macOS 路径转为 Windows；将 Windows 或 UNC 路径转为 macOS。
- **指定目标格式**：通过 `convert --to mac|windows|unc` 强制输出格式；缺少 UNC 根目录时给出明确错误。
- **持久化映射管理**：提供 `add`、`list`、`remove` 和 `config-path` 命令；映射写入用户配置目录，不会随工具更新丢失。
- **可替换已有映射**：同名映射需显式使用 `--replace` 更新，避免误覆盖。
- **批量转换**：一次传入多个路径，或从标准输入读取逐行路径；输出顺序与输入一致。
- **JSON 输出**：`list --json` 和 `convert --json` 便于脚本、自动化和其他工具调用。
- **路径细节保真**：保留 Unicode（包括中文）、空格、点号和末尾目录分隔符；统一输出 macOS 的 `/` 与 Windows/UNC 的 `\`。
- **兼容输入格式**：Windows 源路径可使用 `/` 或 `\` 分隔符；自动剥离完整包裹路径的单/双引号。
- **安全匹配规则**：根目录比较不区分大小写，要求目录边界匹配，并在映射重叠时优先选择最长根目录，避免错误命中相似前缀。
- **输入与配置校验**：拒绝无效绝对路径、控制字符、未知配置字段和重复根目录；配置保存采用原子替换，降低写入中断造成配置损坏的风险。

## 要求

- Python 3.10 或更高版本
- 无第三方依赖

## 快速开始

克隆仓库后，先添加一条映射：

```bash
python3 adress-path-converter/scripts/adress_path_converter.py add \
  --name "video-share" \
  --mac-root "/Volumes/视频素材" \
  --windows-root "Z:" \
  --unc-root '\\nas\video'
```

转换路径：

```bash
# macOS → Windows（自动判断）
python3 adress-path-converter/scripts/adress_path_converter.py convert \
 "/Volumes/视频素材/项目 A/成片/01.mp4"

# Windows → macOS（自动判断）
python3 adress-path-converter/scripts/adress_path_converter.py convert \
  'Z:\项目 A\成片\01.mp4'

# macOS → UNC（指定目标）
python3 adress-path-converter/scripts/adress_path_converter.py convert \
 --to unc "/Volumes/视频素材/项目 A/成片/01.mp4"
```

## 命令参考

| 命令 | 用途 |
| --- | --- |
| `add --name NAME --mac-root PATH --windows-root PATH [--unc-root PATH]` | 新增映射。已有同名映射时加 `--replace` 更新。 |
| `list [--json]` | 列出全部映射。 |
| `remove --name NAME` | 删除指定映射。 |
| `convert [PATH ...] [--to auto\|mac\|windows\|unc] [--json]` | 转换一个或多个路径；不传路径时从标准输入逐行读取。 |
| `config-path` | 显示当前使用的配置文件路径。 |

所有命令都可在子命令前传入 `--config /path/to/mappings.json`，从而使用共享配置或临时配置文件。

### 配置位置

默认配置文件为：

- Windows：`%APPDATA%\adress-path-converter\mappings.json`
- 其他系统：`$XDG_CONFIG_HOME/adress-path-converter/mappings.json`，若未设置则为 `~/.config/adress-path-converter/mappings.json`

也可以用环境变量 `ADRESS_PATH_CONVERTER_CONFIG` 覆盖默认位置。

### 配置格式

```json
{
  "version": 1,
  "mappings": [
    {
      "name": "video-share",
      "mac_root": "/Volumes/视频素材",
      "windows_root": "Z:",
      "unc_root": "\\\\nas\\video"
    }
  ]
}
```

## 测试

```bash
python3 -m unittest discover -s adress-path-converter/tests -v
```

测试覆盖双向转换、UNC、不同分隔符、引号与末尾分隔符、重叠根目录、目录边界、Unicode 配置、重复根目录校验和完整 CLI 工作流。

## 项目结构

```text
adress-path-converter/
├── scripts/adress_path_converter.py  # 命令行工具
├── tests/                            # 单元测试
├── agents/openai.yaml                # Codex 技能界面元数据
└── SKILL.md                          # Codex 技能使用说明
```

## 许可证

本项目采用 [MIT License](LICENSE)。
