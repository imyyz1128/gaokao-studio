# 文衡 高考作文智能写作系统

网安241赵梓言202401050817

GitHub仓库：[imyyz1128/gaokao-studio](https://github.com/imyyz1128/gaokao-studio)

基于FastAPI和OpenAI Python SDK的多用户作文学习应用。用户输入完整高考作文材料，可获得正文、简短审题结论、提纲和审校建议；支持历史检索、收藏、删除及Word导出。首页包含班级姓名学号。

项目使用GitHub仓库保存代码与运行说明，仓库连接和首次上传步骤见第五节。当前提供本地运行版本与Vercel、Supabase部署配置，尚未验证线上部署。本文运行截图已更新为在线模型模式。作文正文、审题提纲、审校建议与历史记录取自已保存的真实在线作文《在便利中保持思考》；真实模型调用需要配置个人API密钥，不能保证实际考试满分。

## 国内免费模型配置

项目默认接入硅基流动https://api.siliconflow.cn/v1，继续使用OpenAI Python SDK，满足课程SDK要求。在https://cloud.siliconflow.cn注册并按平台要求实名认证，在API密钥页面创建密钥；在模型广场确认Qwen/Qwen2.5-7B-Instruct当前输入和输出价格均为 0 元。若已下架或收费，请选择控制台中仍标为免费的文本模型并复制完整模型ID；不要选Pro/ 版本。免费范围和限额可能调整，不承诺永久免费，也不自动切换付费模型。

在 .env中配置：

```dotenv
OPENAI_API_KEY=你申请的硅基流动密钥
OPENAI_BASE_URL=https://api.siliconflow.cn/v1
OPENAI_MODEL=Qwen/Qwen2.5-7B-Instruct
OPENAI_API_MODE=chat
DEMO_MODE=false
```

OPENAI_API_KEY沿用SDK的变量名，此处填写的是硅基流动密钥，不是OpenAI密钥。保存后重启服务。尚未申请密钥时保持DEMO_MODE=true。免费小模型的写作能力可能弱于大型付费模型，需要人工审阅。每次作文包含初稿与修订两次请求；超限时等待后重试。已核实本地存在mode=live的在线生成记录，并通过实际页面展示。更新截图时新请求返回429 RPM limit exceeded，因此正文等截图使用此前成功保存的在线结果，未使用离线示例替代。遇到此类限流应等待配额恢复后重试。

官方参考：[快速上手](https://docs.siliconflow.cn/docs/userguide/quickstart)、[免费模型与限额](https://docs.siliconflow.cn/docs/userguide/faqs/rate-limit-and-upgradation)。

## 一 环境与启动

要求Python 3.12 或更新版本。进入项目根目录，在PowerShell中运行：

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
Copy-Item .env.example .env
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload
```

浏览器打开http://127.0.0.1:8000 ，接口文档为 /docs。默认示例配置开启DEMO_MODE=true，不消耗模型额度，任何题目均返回固定演示文章，并明确标注。首次注册自己的账号后登录，无预置通用管理员账号。用户名为 3–24 位字母、数字或下划线，密码至少 8 位。

真实生成：在 .env填入OPENAI_API_KEY，将DEMO_MODE=false；设置账户可用且支持Chat Completions JSON输出 的OPENAI_MODEL。示例模型为Qwen/Qwen2.5-7B-Instruct，实际免费状态和可用性以硅基流动控制台为准。OPENAI_BASE_URL默认是硅基流动地址，兼容服务默认使用Chat Completions JSON模式（OPENAI_API_MODE=chat），也可设置responses使用Responses结构化输出；不支持时会报告失败。将JWT_SECRET替换为至少 32 位随机字符串，可运行python -c "import secrets; print(secrets.token_urlsafe(48))" 生成。重启服务生效。不要提交 .env。

本地默认SQLite，数据保存在启动目录studio.db。云端必须使用持久PostgreSQL；Vercel环境会拒绝使用SQLite。密钥只留在后端，浏览器不接收API Key。

## 二 功能运行说明与截图

以下8张截图均在在线模型模式下截取。首页、注册、登录与方法库展示在线环境界面；正文、审题、审校与历史截图展示账号中已保存的真实在线结果。示例正文为1081字符，超过900字目标的允许范围，界面如实显示“长度待调整”，该结果仍需人工修改，不代表作文质量或字数完全达标。

### 1 作文工作台

左侧切换工作台、作文集和方法库。输入题目与完整材料，选择体裁、目标字数及可选写作重点。技术与思考、扎根与成长按钮可填入练习题。右上角显示真实模型或离线演示模式；侧栏和页脚均展示作者信息。

![首页与作文输入](docs/screenshots/01-home.jpg)

### 2 注册登录与退出

点击右上角“登录 / 注册”，切换注册并填写账号密码；注册后使用相同凭据登录。错误信息在弹窗展示。登录后右上角显示用户名，点击“退出”清理会话及当前页面作文数据。

![账号注册](docs/screenshots/02-register.jpg)

![账号登录](docs/screenshots/03-login.jpg)

### 3 作文生成与阅读

登录后点击生成，页面显示处理中状态。在线模式依次调用模型写初稿、审校修订，保存最终结果。预览显示正文字符数（含标点，不含空白，不含标题与解析）；真实输出偏离目标 90%–115% 时显示“长度待调整”。离线演示始终显示固定示例提示，不按输入重新写作。

![作文正文与收藏导出](docs/screenshots/04-result.jpg)

### 4 审题提纲与审校建议

使用正文上方的标签查看审题结论与提纲，再查看具体审校建议。它们是学习辅助说明，不是高考评卷结论。完整核心提示词见app/prompts.py及docs/核心提示词.md。

![审题与提纲](docs/screenshots/05-analysis.jpg)

![审校建议](docs/screenshots/06-review.jpg)

### 5 收藏 复制与Word导出

点击“收藏”可切换收藏状态，在作文集筛选；“复制正文”使用浏览器剪贴板，权限不足时可手动选中文本复制；“导出Word”下载essay.docx，包含标题、正文、审题与评析，并为演示结果标明来源模式。Word文件由后端基于当前用户所属记录生成。

### 6 我的作文集

自动保存成功生成的记录。搜索题目、标题或正文，可只看收藏，刷新列表，点击阅读回到工作台。删除前弹出确认，删除后不可通过界面恢复。列表展示最近 200 条，每个用户只可读写自己的记录。需要长期备份时导出Word或备份数据库。

![历史搜索 收藏筛选 阅读与删除](docs/screenshots/07-history.jpg)

### 7 写作方法库

方法库展示审题、论证、表达和审校四类方法，并说明源资料的类型差异。20 份Word文本去重得到 19 份，02 与 14 重复；03 为英语应用文，06、18 为开头素材。分析记录见docs/范文规律与提示工程.md及docs/corpus-manifest.json。原始范文不随项目公开分发。

![写作方法库](docs/screenshots/08-method.jpg)

## 三 技术实现

前端为原生HTML CSS JavaScript，同源调用FastAPI。OpenAI SDK默认通过硅基流动Chat Completions请求JSON，再由Pydantic校验并约束title、essay、analysis、outline、review；第一次生成初稿，第二次提交初稿与实际字数进行修订。发生配置缺失、超时、拒绝或无有效结构时返回错误，不把失败偷偷替换成演示文章。每次模型请求超时 95 秒，不自动重试。

SQLAlchemy支持SQLite和PostgreSQL。users保存账号及PBKDF2 SHA256 加盐密码摘要（600000 次迭代），essays保存owner、题目、结果、收藏与时间。所有单条读取、导出、收藏和删除均检查owner。12 小时JWT存于HttpOnly SameSite Strict Cookie；Vercel使用Secure Cookie。跨源写请求被拒绝，页面设置CSP，输出通过textContent展示。generation_slots表提供跨实例生成租约，限制同一用户同时生成，5 分钟超时恢复。当前不包含邮箱验证、密码重置、管理员后台、全站额度或登录限流；公开大规模运行前需补充这些运维能力。

主要接口：POST /api/register、/api/login、/api/logout；GET /api/me、/api/health；GET和POST /api/essays；GET和DELETE /api/essays/{id}；PATCH /api/essays/{id}/favorite；GET /api/essays/{id}/export。完整请求格式可查 /docs。

目录：app为后端与提示词，static为网页，data/demo.json为固定示例，pyproject.toml声明Vercel入口，scripts为范文分析脚本，tests为集成测试，docs为截图与实验资料。

## 四 测试与验证

在根目录运行python -m pytest -q。测试覆盖注册、重复用户名、错误密码、会话、未登录访问、生成保存、收藏、检索、导出、删除、跨账号读取和修改拒绝、跨源写拒绝、输入校验、缺少密钥后的租约恢复。mock测试检查两阶段SDK调用、国内Chat Completions JSON校验、截断输出拒绝与Pydantic输出结构，不会访问真实模型。

本次验证结果：4 个集成测试通过；原有浏览器测试覆盖注册登录、离线示例、标签切换、收藏与历史、方法库及退出；现已补充在线模式界面及真实在线结果的正文、提纲、审校、历史截图；导出的DOCX通过ZIP文件结构检查。未执行真实模型质量评测、Supabase远程连接或Vercel线上验证。具体模型质量对照方案见范文规律文档。

## 五 连接GitHub仓库与上传代码

### 1 创建远程仓库

登录GitHub，点击右上角“+”中的“新的存储库”，仓库名称建议填写`gaokao-studio`。为了方便课程验收，可选择公开仓库。创建时不要自动添加README、.gitignore或许可证，因为本项目已包含README和.gitignore。创建完成后复制HTTPS仓库地址。

### 2 初始化本地仓库

在项目根目录（包含README.md和requirements.txt的目录）打开PowerShell，逐行执行以下命令。用户名与邮箱填写自己的信息；已配置过可以跳过两条`git config`命令。

```powershell
git init
git config user.name "你的GitHub用户名"
git config user.email "你的GitHub邮箱"
git status --short
```

确认待上传内容中不包含`.env`、`.venv`、数据库和API密钥。项目已有.gitignore，会忽略这些本地配置。然后提交代码：

```powershell
git add .
git commit -m "Build FastAPI essay writing studio"
git branch -M main
```

### 3 连接远程仓库并推送

本项目的远程仓库地址为`https://github.com/imyyz1128/gaokao-studio.git`，可使用以下命令连接并上传。

```powershell
git remote add origin https://github.com/imyyz1128/gaokao-studio.git
git remote -v
git push -u origin main
```

首次推送时按提示完成GitHub认证。若提示`remote origin already exists`，先执行`git remote -v`检查地址；仅在地址需要修改时执行`git remote set-url origin https://github.com/imyyz1128/gaokao-studio.git`，再推送。若远程仓库已有其他提交，应先检查并合并，不要直接强制推送覆盖。

推送成功后，刷新GitHub仓库页面，确认能看到README、app、static、docs和requirements.txt，且README中的截图能正常显示。仓库中已配置GitHub Actions测试，可进入Actions页面查看执行结果。浏览器地址栏中的真实仓库页面地址，就是实验需要提交的GitHub仓库地址。

### 4 后续更新

修改代码、截图或说明书后，在项目根目录执行：

```powershell
git add .
git commit -m "Update project documentation"
git push
```

不要上传.env、API密钥、个人数据库或原始范文。若密钥曾经提交到仓库，仅删除文件不足以撤销密钥，应在对应平台立即撤销并重新申请。

## 六Vercel与Supabase部署

1. 在Supabase创建项目，从Connect获取Transaction pooler连接串，将密码特殊字符URL编码。后端DATABASE_URL使用postgresql+psycopg:// 开头并附加sslmode=require。该应用通过后端数据库连接管理自有用户表，不使用Supabase Auth。
2. 建议建立专用数据库角色与schema，仅授予应用表所需权限；不要向浏览器暴露数据库密码。若使用public schema，需在Supabase关闭这些应用表的Data API暴露或启用RLS且不添加anon/authenticated访问策略；应用所有请求仍需通过后端owner检查。正式运行避免使用拥有全部数据库权限的角色。
3. 在Vercel导入已上传的GitHub仓库，根目录选本项目，使用FastAPI自动检测；pyproject.toml将入口指向app.main:app，vercel.json设置函数最长 300 秒。安装依赖使用requirements.txt，不需要Node构建。
4. 在Vercel环境变量配置DATABASE_URL、JWT_SECRET、OPENAI_API_KEY、OPENAI_MODEL、DEMO_MODE=false；国内模型配置OPENAI_BASE_URL=https://api.siliconflow.cn/v1 和OPENAI_API_MODE=chat。不要使用SQLite。应用首次启动创建缺失表，数据库角色需有建表权限；后续可收紧权限并采用迁移管理。
5. 部署后访问 /api/health，应显示live；注册两个账号，分别生成，确认记录隔离与导出，再刷新页面检查数据持久化。在Vercel日志排查模型超时或数据库连接错误。函数时长及平台限制以账户方案为准，超时后可稍后查看历史避免盲目重复调用。

GitHub仓库连接与代码上传完成后，可继续执行本节的云端部署步骤。仓库上传不等于网站上线；完成Vercel部署与验证后，再将实际访问地址和线上截图补充到本说明及提交文档中。

## 七 提交清单与参考

提交真实GitHub仓库地址、由本README转换的README说明书.docx、docs/核心提示词.md。README包含本地在线模式与真实在线结果截图；在线模式表示调用配置，实际文章仍需人工检查，不能据此保证考试得分。提交Word说明书前应以最终README和截图重新转换。

官方参考：

- [OpenAI结构化输出](https://developers.openai.com/api/docs/guides/structured-outputs)
- [Vercel FastAPI部署](https://vercel.com/docs/frameworks/backend/fastapi)
- [Supabase PostgreSQL连接](https://supabase.com/docs/guides/database/connecting-to-postgres)
