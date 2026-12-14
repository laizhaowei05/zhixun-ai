# AI 助教 / AI 陪练 交互设计核查（仅收录可核实事实）

> 判定规则：**已确证**＝官方页面/官方仓库源码/官方帮助中心/权威媒体直接支持；**未确证**＝查不到官方依据，不做推测。
> 本次可打开的官方源受限：`support.khanacademy.org`、`help.codecademy.com`、`leetcode.com` 均返回 403（Cloudflare），故部分条目只能记「未确证」。

## 0. 核查覆盖

| 产品 | 官方来源可核验度 |
|---|---|
| GitHub Copilot Chat | 高（docs.github.com ＋ VS Code 官方文档仓库源码） |
| 力扣 LeetCode | 中高（官方更新日志＋Plus 会员权益页＋题目页实测；AI 面板形态未确证） |
| Duolingo | 中高（官方博客＋CNET） |
| 科大讯飞 AI 学习机 / 小猿AI / 超星学习通 / 通义灵码 | 中（官网＋官方手册） |
| Khanmigo | 高（官网＋官方博客＋含 Khan Academy 共同作者的学术论文；帮助中心 403） |
| 码上 / CodeGeeX 教师版 / 雨课堂 / 好未来 | 低至无 |

## 1. GitHub Copilot Chat

- **A 位置**：Chat view 开在 **Secondary Side Bar**（右侧副侧边栏），侧边栏是**默认布局**；另有 Editor tab、Separate window；`Quick Chat` 是「开在编辑器顶部的轻量面板」，`inline chat` 是编辑器内原地出现（`Ctrl+I`，出 diff ＋ Keep/Undo）。[VS Code 官方 chat-view](https://raw.githubusercontent.com/microsoft/vscode-docs/refs/heads/main/docs/agents/run/chat-view.md)、[inline-chat](https://raw.githubusercontent.com/microsoft/vscode-docs/refs/heads/main/docs/chat/inline-chat.md)
- **A 默认展开？**—**未确证**。官方只说侧边栏是 default layout，从未声明面板默认可见/展开；旁证是条件句「**If** the chat view is not already displayed, select **Open Chat**」。[chat-in-ide](https://raw.githubusercontent.com/github/docs/refs/heads/main/content/copilot/how-tos/chat-with-copilot/chat-in-ide.md)
- **B 触发**：完全用户主动（打开面板→输入→`/`命令）。**无「不要剧透」开关**。
- **C 分级提示**：**无**。官方模式只有 Agent / Plan / Ask 三档（非提示分级）。[同上](https://raw.githubusercontent.com/github/docs/refs/heads/main/content/copilot/how-tos/chat-with-copilot/chat-in-ide.md)
- **D 防直接给答案**：**有官方「把 Copilot 当导师」教学法页面**——「set up GitHub Copilot to act as a **tutor**… **rather than relying on it to write your code for you**」；做法是关掉 `github.copilot.enable` 并让用户自写 `.github/copilot-instructions.md`（官方示例文案含「**but do not provide solutions**… **Do not provide code snippets, even if I ask you**」）。**关键：这是用户自写指令，不是内置模式**，也没有官方命名为 learning/guarded mode 的功能。[GitHub 官方 Learn to code](https://docs.github.com/en/get-started/learning-to-code/setting-up-copilot-for-learning-to-code)
- **E 呈现**：聊天消息流 ＋ 富交互元素（代码块、按钮、文件树）；Responses 顶部有可展开的 **Used n references** 折叠项；工具调用可折叠（`chat.agent.thinking.collapsedTools` 默认 `always`）。[chat-in-ide](https://raw.githubusercontent.com/github/docs/refs/heads/main/content/copilot/how-tos/chat-with-copilot/chat-in-ide.md)、[ai-settings](https://raw.githubusercontent.com/microsoft/vscode-docs/refs/heads/main/docs/agents/reference/ai-settings.md)
- **E 彩蛋（很值得抄）**：Visual Studio 官方记载——当你问的是**理解代码**类问题时，代码块的 `Copy code block` / `Insert in new file` 按钮**不出现**。这是「按意图隐藏抄走入口」的官方实现。[VS Copilot Chat](https://learn.microsoft.com/en-us/visualstudio/ide/visual-studio-github-copilot-chat?view=vs-2022)
- **F 教师/管理员控制**：**无教育专用「AI 帮多少」配置**（未确证）。可用的是通用企业策略：`ChatAgentMode`（关掉后 Agent 选项消失，但仍可用 ask/edit 解释与改文件）、Content exclusion、组织自定义指令（官方注明「express preferences and **don't enforce** organizational policies」）。[VS Code 企业 AI 策略](https://raw.githubusercontent.com/microsoft/vscode-docs/refs/heads/main/docs/enterprise/ai-settings.md)、[content exclusion](https://docs.github.com/en/copilot/concepts/context/content-exclusion)
- **确有 `/explain` 与 `/help`**：VS Code `/explain` ＝「Explain a code block, file, or programming concept.」；`/help` ＝「List the agents and slash commands available in a local Ask chat.」[VS Code 速查表](https://raw.githubusercontent.com/microsoft/vscode-docs/refs/heads/main/docs/agents/reference/ai-features-cheat-sheet.md)、[GitHub 速查表](https://raw.githubusercontent.com/github/docs/refs/heads/main/content/copilot/reference/chat-cheat-sheet.md)。**「Learning 模式」本身：未确证（不存在）**。

## 2. 力扣 LeetCode

- **命名已确证**：AI 功能官方名为「**Leet 智能助手**」（`Ask Leet`），非「AI 助教」。[力扣官方产品更新日志](https://leetcode.cn/discuss/post/3144606/chan-pin-geng-xin-ri-zhi-by-leetcode-5nx9/)
- **B 触发方式（已确证，双通道）**：①「**选中即问**：题面、题解、报错信息，选中即可获得精准解答」；②「**快捷指令**：解析思路、优化代码、生成用例、调试修复」。即**用户主动**，无判题失败自动弹出。[同上](https://leetcode.cn/discuss/post/3144606/chan-pin-geng-xin-ri-zhi-by-leetcode-5nx9/)
- **已确证的能力**：题目级上下文（自动识别当前题目）、Quick Fix（开启智能模式后一键分析并修复编辑器错误）、智能搜索题解、提交结果分析（解题思路分析／性能优化建议／代码质量反馈）。[同上](https://leetcode.cn/discuss/post/3144606/chan-pin-geng-xin-ri-zhi-by-leetcode-5nx9/)
- **配额（已确证）**：Plus 会员「每月获得 **500 次**高级模型额度」，且支持自定义快捷指令与历史记录管理。[同上](https://leetcode.cn/discuss/post/3144606/chan-pin-geng-xin-ri-zhi-by-leetcode-5nx9/)
- **C 分级提示（Hint 1/2/3 逐级解锁、消耗积分/会员）**：**未确证，且有反证**。①官方 Plus 会员页完整列出「**10 大经典会员专属特权**」——3000+ 名企面试题、LeetBook 专享、Playground 不限量、自定义/企业模拟面试、面试热度、极速判题、**编辑器智能模式**、Debugger、**10% 积分奖励加成**、云端储存——**其中没有任何「提示/Hint 解锁」类特权**；②我实际抓取力扣题目页（`/problems/bulls-and-cows/description/`），呈现的「提示」仅有**题干输入约束**（`1 <= secret.length…`），**未出现 Hint 1/2/3 手风琴结构**；③官方更新日志中亦无 Hint 分级或积分解锁条目。**结论倾向：力扣当前不存在「逐级解锁的 Hint 1/2/3」机制。** [力扣 Plus 会员页](https://leetcode.cn/premium-payment/)、[题目页实例](https://leetcode.cn/problems/bulls-and-cows/description/)
- **积分体系确实存在**：Plus 享有「10% 积分奖励加成」，说明力扣有积分（LeetCoin）体系，但官方未将其与提示解锁关联。[力扣 Plus 会员页](https://leetcode.cn/premium-payment/)
- **D 防直接给答案 / guarded mode**：**未确证**，官方日志未见此声明。**E 呈现形态**：面板具体是侧栏/抽屉/浮层**未确证**（需登录态截图）；**F 教师侧控制**：**未确证**（力扣无教师角色）。

## 3. Duolingo（作为「分级提示」参照，实际机制不同）

- **B 触发（已确证）**：**点按触发，且答对答错都出现**——官方两张截图分别是绿底「Correct!」和红底「Incorrect」弹窗，**两者都带 `Explain My Answer` 按钮**；且官方把「**More control:** Choose whether you want feedback on a mistake」列为卖点，即默认不自动展开。[Duolingo 官方博客](https://blog.duolingo.com/explain-my-answer-now-free/)
- **D/E 已确证**：解释会**同时给正确答案与你的错误答案**（截图显示 `el niño` vs `la niño`），再给规则解释＋对比例句（`El niño y sus padres. / La niña y sus padres.`）——即**「对照＋规则＋反例」三段式**，而非只给答案。[同上](https://blog.duolingo.com/explain-my-answer-now-free/)
- **计费已确证**：2023 年随 Duolingo Max 付费上线，**2026-01-01 起对全部学习者免费**；支持西/法/德/日/葡/意/韩。[同上](https://blog.duolingo.com/explain-my-answer-now-free/)、[CNET 报道](https://www.cnet.com/tech/services-and-software/duolingos-explain-my-answer-free/)
- **可追问**：有报道称可像聊天一样追问，但**未在官方博客中出现**，故记**未确证**。**「关闭提示(hints off)」设置：未确证**（仅见论坛提问，无官方文档）。

## 4. 中国 AI 助教 / 陪练产品

**科大讯飞 AI 学习机**
- **D 已确证**：官方原话「它**不再直接给出答案**，而是通过**启发式互动讲解**，引导孩子逐步解答难题」。[官方新闻](https://edu.iflytek.com/about-us/news/company-news/1097)
- **F 已确证（家长侧，而非教师侧）**：家长管理—设备守护模块提供「**答案守护**」，开启「问作业搜题锁定」后拍照搜题**不显示答案与解析**——这是本次核查中**唯一找到的「防剧透开关」实例**。[讯飞官方知识站](https://zskzs.iflytek.com/myfiles/33dadc12-9aa5-4f28-9409-64276e2c4459/gzhqd.html)
- **E**：官方称「多模态启发式讲解」＝讲解＋试题圈画＋重点板书，「AI 板书沉浸式讲解」「可视化思维链」。[官网产品页](https://edu.iflytek.com/solution/family/learning-pad)
- **A/C 未确证**：官方未描述面板展开态与位置，也无「一级/二级提示」命名。

**猿辅导 小猿AI**
- **D 已确证**：官方描述「**AI老师1对1答疑，启发式思维引导**……**不止『给答案』，更教『思考』**」。[App Store 官方页](https://apps.apple.com/cn/app/id1325419855)
- **E**：错题含「错因分析与错题讲解」「生成改进方案与解题要点」，答疑为视频＋1对1追问。**A/C/F 未确证**。

**超星学习通 AI 助教**
- **F 已确证（配置项最具体）**：后台「技能设置」逐项开闭——**知识图谱问答、文献传递问答、微应用推荐、阈值设置**（官方：「阈值越高，匹配精准性越高，匹配范围越小」）；知识库支持预录答案＋相似问法（「一课一库」）；可开「猜你想问」、自定义「未知问题回复语」。[高校教务处发布的官方使用手册](https://jwc.bucea.edu.cn/docs//2024-12/4632fea5661044ea917163410e295357.docx)
- **D 反例**：官方手册**未**声明不直接给答案，反而写「提供相应的**答案**和服务」（即「答案型」而非「引导型」助教）。**C 未确证**。

**阿里云 通义灵码**
- **A 已确证**：「**右侧边栏**：展示编码助手的会话界面」——右侧栏会话式。[阿里云帮助中心](https://help.aliyun.com/zh/lingma/getting-started/lingma-ide-get-started)
- **B/C/D/F 未确证**：官方校园页仅高校公开课、人才认证、校园大使等生态内容，**无课程级 AI 管控项**。[通义灵码校园页](https://lingma.aliyun.com/lingma/campus)

**重要纠错**：**「码上」不是字节跳动产品**。官方表述为「**北京邮电大学** EZCoding 雏雁/大创团队自主研发、运营和支撑的大模型赋能的智能编程教学应用平台」，已至 V2.0。[北邮网络中心](https://nic.bupt.edu.cn/info/1004/1883.htm)
**CodeGeeX 校园版**：官网标题确证「**支持AI课程助教**，编程课程学习的好帮手」，但《使用手册》托管于飞书 wiki、需鉴权，**A–F 全未确证**；**「CodeGeeX 教师版」官方页面未找到**。[campus.codegeex.cn](https://campus.codegeex.cn/home?from=codegeex_web)、[手册链接](https://zhipu-ai.feishu.cn/wiki/Jt6nwmdudi74rzkBHy3cnDuWnVd)
**雨课堂**：官网与帮助中心仍为旧版内容，**未出现「AI 助教」**，未确证。[yuketang.cn/help](https://www.yuketang.cn/help)

## 5. Khanmigo

- **D 已确证（官方最强声明）**：「Unlike other AI tools such as ChatGPT, Khanmigo **doesn't just give answers**. Instead, with limitless patience, it **guides learners to find the answer themselves**」；学习者页另有「**Deep learning, no answers** / Unlike ChatGPT, Khanmigo **never gives you the answer**」，以及「Khanmigo helps you flex your brain muscles by **never giving you the answer**」。官方与学术文献均以「**Socratic tutor**」指称其角色，早期「Tutor Me」也确为独立 AI Activities 入口。[khanmigo.ai](https://khanmigo.ai/)、[khanmigo.ai/learners](https://khanmigo.ai/learners)、[同行评议论文（Khan Academy 首席学习官为共同作者）](https://arxiv.org/html/2605.04816v2)、[带截图实测](https://www.controlaltachieve.com/2023/12/edtech-cool-tool-khanmigo.html)
- **A 位置与默认态（已确证，且有 2026 年反转）**：早期形态是「**练习页上的 chat icon，学生点击才打开**」，但 **2026-01-29 起 Khan Academy 把导师改为页面加载后默认自动展开**——原文「On January 29, 2026 … Khan Academy switched the tutor to **open by default shortly after page load**」。官方口径呼应：「**more visible while they're working on problems**」「**embedded directly into the learning platform—not tacked on**」。形态是全站 **text-to-text chat window**，练习旁还有 suggested prompts。至于是右侧栏/抽屉/浮层，**未确证**。[Khan Academy 参与的 EdWorkingPaper 26-1551](https://edworkingpapers.com/sites/default/files/ai26-1551.pdf)、[官方博客 1](https://blog.khanacademy.org/learning-in-the-open-what-ai-is-and-isnt-changing/)、[官方博客 2](https://blog.khanacademy.org/khan-academy-reimagined-for-districts-2026/)
- **B 触发（已确证，含官方「时机分层」）**：官方明确「**differentiated how Khanmigo supports students before and after they attempt a problem**」「Instead of waiting for students to ask the perfect question, it offers help in the moment they need it」。答错后它会深入追问，并**以 worked example（范例解答）形式给出答案**。**「不要剧透」不是用户开关，而是内部护栏指标**——官方把「giving the answer away before a student submitted a response（学生提交前就泄题）」当作要压降的指标，一次改动「reduced giving away the answer by **50%**」。[官方博客](https://blog.khanacademy.org/learning-in-the-open-what-ai-is-and-isnt-changing/)、[arXiv 2605.04816v2](https://arxiv.org/html/2605.04816v2)、[官方博客：Building a Better AI Tutor](https://blog.khanacademy.org/how-khan-academy-is-building-a-better-ai-tutor-our-most-recent-learnings/)
- **A/B 控件文案（已确证 1 个，其余否证）**：`"Tutor Me"` 存在——「a prominent **"Tutor Me" control at the lower right of the screen**, beside the buttons for advancing to the next question」；官方还使用 **`TutorMe mode`** 与 **`companion mode`** 两个命名（companion mode 在 Khan Academy 题目上给 hints 与引导反思，TutorMe mode 处理学生自带问题）；hints 与 worked examples 确认存在但**官方未给出按钮字符串**。[EdWorkingPaper](https://edworkingpapers.com/sites/default/files/ai26-1551.pdf)、[arXiv Fig.3a/3b](https://arxiv.org/html/2605.04816v2)
  - **以下文案全部未确证（不得声称存在）**：`"Make it easier"`、`"Make it harder"`、`"Show me an example"`、`"Get a hint"`、`"Explain"`、`"Skip"`。
- **C 分级提示**：**无 L0–L4 / hint ladder 的官方命名**。但有**官方文档化的渐进逻辑**：设计原则为「if a student has any idea how to solve it, they should make an attempt. **If they do not, they should get a hint**」，据此重设计为「encourages students to make an attempt and **provides hints when needed**」。[arXiv 2605.04816v2](https://arxiv.org/html/2605.04816v2)
- **D 补充（重大发现）**：苏格拉底式并非终点——该论文含专节 **"The walkback of socratic tutoring"**，记述 Khan Academy 主动回撤纯苏格拉底策略；起点亦被记录为「The very first prompt … started with the direction, **"You are a socratic tutor."**」。[arXiv 2605.04816v2](https://arxiv.org/html/2605.04816v2)
- **D 记录可见性（已确证）**：「For students in classrooms, **their entire conversations are viewable by their teacher** (and conversations in individual accounts are visible to parents)」——教师看到的是**完整对话**，而非「看了几级提示」的计数指标（后者**未确证**）。[arXiv 2605.04816v2](https://arxiv.org/html/2605.04816v2)
- **E 呈现**：**聊天消息流**（text-to-text chat window），非结构化卡片；支持语音输入＋朗读回复。[EdWorkingPaper](https://edworkingpapers.com/sites/default/files/ai26-1551.pdf)、[khanmigo.ai/learners](https://khanmigo.ai/learners)。**能否折叠面板：未确证。**
- **F 教师侧控制**：家长可为自己最多 10 名子女开关 Khanmigo；**教师不能自行给学生开通**（课堂使用仅经学校/学区实现）。教师侧已确证的只有**查看类**能力：官方合作方截图教程显示 设置 → `Khanmigo` → 勾选框 `Enable Khanmigo for yourself` → `Save changes`；另有「Class Snapshot」「Summarize Student Chat History」。帮助中心确有 `How do I edit my students' Khanmigo settings?` 一文（仅标题级可见，正文 403），故「教师能否调『AI 帮多少』」**未确证——现有证据只支持『查看/标记/开关』，不支持『严格度或提示上限』旋钮**。[khanmigo.ai FAQ](https://www.khanmigo.ai/)、[KAV 官方教师指南（截图）](https://kav.edu.vn/huong-dan-su-dung-khanmigo-danh-cho-giao-vien/)、[官方报告帮助页（403）](https://support.khanacademy.org/hc/en-us/articles/29473549307277-What-reports-does-Khan-Academy-offer-teachers-to-monitor-their-students-Khanmigo-use)

## 6. 有官方文档的「渐进/闸门式」提示参照

- **Codewars：不是分级提示，是「答案闸门」**——官方明确列出看到题解的两个条件：①**已完成该 kata**；②「**forfeited their honor**：click the `Unlock Solutions` button within the kata trainer. This will **forfeit any honor and rank progression**」——用荣誉与段位作为解锁答案的代价。呈现位置官方列为 `Solutions` tab、Discourse 的 `View solution` **collapsible**、trainer 的 `Past solutions` tab。[Codewars 官方文档](https://docs.codewars.com/concepts/kata/solutions/)、[Viewing Solutions](https://docs.codewars.com/getting-started/solutions/)
- **Codecademy / Brilliant / 其他**：`help.codecademy.com` 被 Cloudflare 拦截（403），Brilliant 官方帮助仅有交互与 Ask Koji 问答，**未确证**存在官方文档化的分级提示阶梯。

## 7. 对设计最有用的 6 条可复用结论

1. **「默认收起＋点按才给」曾是共识，但已被 Khanmigo 打破**：Duolingo 把「Choose **whether** you want feedback」当卖点，Copilot 需主动开面板；而 Khanmigo 于 **2026-01-29 改为加载后默认自动展开**，官方理由是让它「more visible while they're working on problems」。**这是本次核查中最值得注意的趋势反转：从「藏着等人来问」转向「常驻在场」。**（[Duolingo](https://blog.duolingo.com/explain-my-answer-now-free/)、[Khanmigo EdWorkingPaper](https://edworkingpapers.com/sites/default/files/ai26-1551.pdf)、[官方博客](https://blog.khanacademy.org/learning-in-the-open-what-ai-is-and-isnt-changing/)）
2. **「不给答案」是文案主张，不是产品机制**：Khanmigo 用「never gives you the answer」这类**官方措辞**承诺，但公开文档里**查不到**任何名为 learning mode / guarded mode / Socratic mode 的可配置开关（Copilot 侧尤其明确：只能靠用户自写 instructions 实现）。更关键的是 Khanmigo 官方论文专节记录了 **"The walkback of socratic tutoring"**——纯苏格拉底策略被主动回撤。[GitHub 官方](https://docs.github.com/en/get-started/learning-to-code/setting-up-copilot-for-learning-to-code)、[arXiv](https://arxiv.org/html/2605.04816v2)
3. **唯一确证的「防剧透开关」出现在家长侧**：讯飞「答案守护」。Khanmigo 的「不提前泄题」则**不是开关而是内部 KPI**（官方称一次改动降 50%）。这是「用户可控」与「厂商自控」两条路线的清晰对照。[讯飞](https://zskzs.iflytek.com/myfiles/33dadc12-9aa5-4f28-9409-64276e2c4459/gzhqd.html)、[Khan Academy](https://blog.khanacademy.org/how-khan-academy-is-building-a-better-ai-tutor-our-most-recent-learnings/)
4. **最聪明的按意图降级**：VS 里「问理解类问题时，复制/插入代码块按钮消失」——用**隐藏抄走入口**替代说教。[Microsoft Learn](https://learn.microsoft.com/en-us/visualstudio/ide/visual-studio-github-copilot-chat?view=vs-2022)
5. **「分级提示」在中文 AI 助教里几乎不存在，力扣也不例外**：讯飞、小猿、超星、通义灵码的官方来源中**均未出现**「一级/二级提示」；力扣 Plus 会员的 10 项特权中**没有提示类权益**，题目页也没有 Hint 手风琴。真正有闸门设计的是 Codewars（**用荣誉和段位换答案**，官方原文 `Unlock Solutions` "will forfeit any honor and rank progression"）与 Duolingo（点按换解释）；Khanmigo 有「先尝试、不行才给提示」的**官方设计原则**但**无分级命名**。
6. **教师侧普遍缺「帮多少」的旋钮**：Copilot 无教育专用策略（组织指令官方注明「不强制执行」），Khanmigo 只有**查看完整对话**（而非「用了多少帮助」的计数），超星只有技能开关与匹配阈值，通义灵码无课程级管控。**「提示上限/严格度」这类配置项在本次核查中未在任何产品上确证存在。**

---

### 明确未确证清单（勿引用为事实）

- Copilot 存在官方「Learning / Learning-oriented 模式」——**未确证（实为不存在）**
- Copilot Chat 面板「默认展开」——**未确证**
- 力扣 Hint 1/2/3 逐级解锁、消耗积分/会员、默认折叠位置——**未确证（且 Plus 权益页与题目页均无反证支持，倾向不存在）**
- 力扣 AI 面板的形态（侧栏/抽屉/浮层）与教学定位命名（「AI 助教」）——**未确证**
- Khanmigo 练习内「Make it easier / Make it harder / Show me an example / Get a hint / Explain / Skip」按钮——**未确证（官方来源中均未出现）**
- Khanmigo 面板是右侧栏/抽屉/浮动气泡、以及面板可否折叠——**未确证**
- Khanmigo 存在 L0–L4 分级提示命名、教师端「学生用了多少帮助」的计数指标、教师调节「AI 帮多少」的配置项——**未确证**
- Codecademy「Get a hint」折叠态与 AI Learning Assistant 细节——**未确证（官方帮助中心 403）**
- 讯飞/小猿/超星/通义灵码的提示分级与教师侧严格度配置——**未确证**
- Duolingo「关闭提示」设置、Explain My Answer 可追问——**未确证**
