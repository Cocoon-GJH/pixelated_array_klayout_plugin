# 在 AWS Windows 实例上部署 KLayout 与插件（实测记录）

> 本文只写**实际跑通过**的步骤与结论，全部在 2026-12-14 于 `ap-southeast-2` 实测。
> 平台：Windows Server 2022 Datacenter（Desktop Experience）+ KLayout 0.30.13。

## 1. 实例选型（唯一推荐）

**`m7i-flex.large`**（2 vCPU / 8 GiB）——在 `ap-southeast-2` 的 free-tier-eligible 列表内，
Windows 按需价 **$0.2071/小时**；40 GB gp3 系统盘 $0.096/GB-月。

该规格是实测可用性最低要求：Windows 自身常驻约 1.3 GiB，KLayout GUI 常驻约 0.37 GiB，
再叠加本插件 140 万柱子的版面，8 GiB 才不会频繁换页。

> Free 计划只允许启动 free-tier-eligible 的类型，先用
> `aws ec2 describe-instance-types --filters Name=free-tier-eligible,Values=true --region ap-southeast-2`
> 确认当前账户可用列表。

## 2. 建机（AWS CLI）

```powershell
# IAM：SSM 免密管理，无需开任何入站端口
aws iam create-role --role-name KLayoutEC2SSMRole --assume-role-policy-document file://trust.json
aws iam attach-role-policy --role-name KLayoutEC2SSMRole --policy-arn arn:aws:iam::aws:policy/AmazonSSMManagedInstanceCore
aws iam create-instance-profile --instance-profile-name KLayoutEC2SSMProfile
aws iam add-role-to-instance-profile --instance-profile-name KLayoutEC2SSMProfile --role-name KLayoutEC2SSMRole

# 安全组：零入站（RDP 走 SSM 隧道，不暴露 3389）
aws ec2 create-security-group --group-name klayout-win-sg --description "SSM only" --vpc-id <vpc-id>

# 密钥对（注意下面的 PEM 折行坑）
aws ec2 create-key-pair --key-name klayout-win --key-type rsa --key-format pem --query KeyMaterial --output text

# 启动
aws ec2 run-instances --image-id ami-0af3f124992b0375f --instance-type m7i-flex.large `
  --subnet-id <subnet-id> --security-group-ids <sg-id> --key-name klayout-win `
  --iam-instance-profile Name=KLayoutEC2SSMProfile `
  --metadata-options "HttpTokens=required,HttpEndpoint=enabled" `
  --block-device-mappings '[{"DeviceName":"/dev/sda1","Ebs":{"VolumeSize":40,"VolumeType":"gp3","Encrypted":true}}]'
```

AMI 取值用最新 Windows Server 2022 Full Base：

```powershell
aws ec2 describe-images --owners amazon --filters "Name=platform,Values=windows" `
  "Name=name,Values=Windows_Server-2022-English-Full-Base-*" `
  --query "reverse(sort_by(Images,&CreationDate))[:1].[ImageId,Name]"
```

## 3. 连桌面（不开 3389）

```powershell
aws ssm start-session --target <instance-id> `
  --document-name AWS-StartPortForwardingSession `
  --parameters "portNumber=3389,localPortNumber=13389" --region ap-southeast-2
# 另开窗口
mstsc /v:localhost:13389 /w:1600 /h:900
```

本地必须先装 `session-manager-plugin`，否则 `start-session` 直接报错。

## 4. 安装 KLayout（已验证）

```powershell
# 0.30.14 当时是 404，脚本要准备候选列表
$urls = @(
  'https://www.klayout.org/downloads/Windows/klayout-0.30.14-win64-install.exe',
  'https://www.klayout.org/downloads/Windows/klayout-0.30.13-win64-install.exe'
)
# 实测可用包：318,254,016 bytes（0.30.13）
Invoke-WebRequest -Uri $urls[1] -OutFile C:\Windows\Temp\klayout-install.exe -UseBasicParsing
Start-Process C:\Windows\Temp\klayout-install.exe -ArgumentList '/S' -Wait
```

`/S` 静默安装有效；**`/D=` 会被安装器忽略**，实际落地固定在
`C:\Program Files (x86)\KLayout\klayout_app.exe`。

## 5. 安装插件（Salt 包）

```powershell
$repo = 'C:\work\pixelated_array_klayout_plugin-main'
Invoke-WebRequest -Uri 'https://github.com/Cocoon-GJH/pixelated_array_klayout_plugin/archive/refs/heads/main.zip' `
  -OutFile C:\Windows\Temp\repo.zip -UseBasicParsing      # 实测 58,903 bytes / 28 个文件
Expand-Archive C:\Windows\Temp\repo.zip -DestinationPath C:\work -Force

# Salt 包 = 含 grain.xml 的目录，整体拷进 KLayout home 的 salt\
robocopy $repo "$env:USERPROFILE\KLayout\salt\pixelated_array" /E /XD out __pycache__ .git
```

## 6. 验证（可直接复现）

```powershell
$kl = 'C:\Program Files (x86)\KLayout\klayout_app.exe'
& $kl -v                                   # KLayout 0.30.13
& $kl -b -r probe.py                       # PYA_IMPORT_OK / PYTHON 3.11.6 / LAYOUT_OK dbu= 0.001

# 7 个无头测试
powershell -ExecutionPolicy Bypass -File "$repo\tests\run_all.ps1" -KLayout $kl
# -> 6 通过 + 1 项 gds bytes 失败（见 §7，属版本差异，非几何错误）
```

实测构建结果：**100 patch / 1,400,231 柱 / 228 cells / 2×2 mm**；
24 项校验 `23 PASS + 1 SKIP`（无 gdstk）。

## 7. 版本与 GDS 字节数（重要）

`tests/smoke_build.py` 里 `gds_bytes=113562` 是在 **KLayout 0.29.4** 上测得的。
在 **0.30.13** 上同一份几何写出 **113530** 字节（差 32）。原因已定位到字节级：

- 两个文件的几何记录 payload 的 SHA256 **完全相同**
  （`a4d73111ef4e2df14873e214505a6c8a8900f210d9b644afffda541b59a74d94`）；
- 差异只在 `PROPVALUE`：0.29.4 写 `P(r_nm)=#l100`，0.30.13 写 `P(r_nm)=#100`；
  `P(r_nm)=` 恰好 8 字符，3 位数值时 13→12 字符跨过偶数字节补齐，共 16 条 → 16 × 2 = **32 字节**。

所以：**几何一致，文件大小随 KLayout 版本浮动**，不要把字节数当成跨版本的断言。

## 8. 踩坑清单

| 现象 | 处置 |
|---|---|
| `klayout-0.30.14-win64-install.exe` 返回 404 | 安装脚本按候选列表逐个尝试，0.30.13 可用 |
| 安装退出码 0，但指定的 `/D=` 目录不存在 | 安装器忽略 `/D=`，到 `C:\Program Files (x86)\KLayout` 找 |
| `The specified instance type is not eligible for Free Tier` | 先查 `free-tier-eligible` 列表，只能用其中的类型 |
| `get-password-data --priv-launch-key` 报 `Unable to decrypt password data` | PowerShell 的 `--output text` 把 PEM 折行压成一行；按 64 列重新折行后再解密 |
| `SessionManagerPlugin is not found` | 本地装官方 `SessionManagerPluginSetup.exe`，装完**新开终端** |
| SSM 命令里 KLayout 找不到插件（`SALT_PATHS=[]`） | SSM 以 SYSTEM 运行，home 变成 `systemprofile`；先设 `$env:KLAYOUT_HOME = 'C:\Users\<user>\KLayout'` |
| Windows AMI 上没有 `aws` CLI，沙箱里 S3/HTTP 也不通 | 用 SSM 端口转发 + 裸 TCP 传文件（HTTP 经隧道会被 Windows HTTPAPI 返回 400） |
| GUI 模式 `klayout_app.exe -r script.py` 不执行脚本 | `session 0` 与 `QT_QPA_PLATFORM=offscreen` 都不跑；GUI 行为只能人工验证 |

## 9. 已知限制

- **从 `File ▸ Browse Libraries` 拖 `PatchArray` 进版面会导致 KLayout 0.30.13 崩溃**
  （`Exception code: 0xc0000005`，栈 `klayout_laybasic → klayout_edt`）。已排除的假设与复现步骤
  见仓库 issue 列表；批处理构建不受影响。
- 无头测试的 `gds bytes` 断言对 KLayout 版本敏感（见 §7）。

## 10. 成本

运行中 **$0.2071/小时** + 磁盘 **$3.84/月**（停机也计）。实测 4 小时 18 分 ≈ **$0.94**。
用完就 `stop-instances`。

```powershell
aws ec2 stop-instances --instance-ids <instance-id> --region ap-southeast-2
```
