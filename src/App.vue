<script setup lang="ts">
import {
  computed,
  ref,
  nextTick,
  onMounted,
  onErrorCaptured,
  watch,
} from "vue";
import {
  Plus,
  BookOpen,
  UsersRound,
  SlidersHorizontal,
  Search,
  Smartphone,
  PanelLeft,
  PanelRight,
  ChevronDown,
  SendHorizontal,
  Square,
  Feather,
  Cloud,
  Quote,
  RefreshCw,
  Pencil,
  GitBranch,
  Trash2,
  ChevronLeft,
  ChevronRight,
  ChevronsRight,
  NotebookPen,
  ChevronUp,
  UserRound,
  Menu,
  X,
  Activity,
  BookMarked,
  FileUp,
  HardDriveDownload,
  ImagePlus,
  ArrowLeft,
  Download,
  Sparkles,
  ScrollText,
  Layers,
  History,
  Undo2,
} from "lucide-vue-next";
import {
  api,
  request,
  clone,
  image,
  upload,
  type Index,
  type ModelSettings,
  type Story,
  type Card,
  type Checkpoint,
} from "./api";
import Book from "./Book.vue";
import ModelPanel from "./ModelSettings.vue";
const catalog = ref<ModelSettings>();
import LineText from "./LineText.vue";

const index = ref<Index>(),
  story = ref<Story>(),
  models = ref<string[]>([]);
const dialog = ref(""),
  menu = ref(false),
  portrait = ref(true),
  collapsed = ref(false),
  search = ref("");
const error = ref(""),
  draft = ref(""),
  pending = ref(""),
  stream = ref(""),
  status = ref(""),
  controller = ref<AbortController>();
const log = ref<HTMLElement>(),
  input = ref<HTMLTextAreaElement>(),
  panel = ref<HTMLDialogElement>();
const locked = computed(() => !!controller.value || story.value?.busy);
const current = computed(
  () =>
    story.value?.effective ??
    index.value?.config.presets[
      story.value?.preset ?? index.value.config.active
    ],
);
const onlineName = computed(
  () => catalog.value?.providers[current.value?.provider ?? ""]?.name,
);
const onlineReady = computed(
  () => catalog.value?.providers[current.value?.provider ?? ""]?.configured,
);
const sessions = computed(
  () =>
    index.value?.stories.filter((x) =>
      (x.name + x.title).includes(search.value),
    ) || [],
);
const card = ref<Card>(),
  conf = ref<Index["config"]>(),
  ci = ref(0),
  pin = ref("");
const groupMode = ref(false),
  castIds = ref<string[]>([]),
  scenario = ref(""),
  target = ref(""),
  speaking = ref(""),
  viewId = ref(""),
  auto = ref(false);
const sceneDraft = ref<Story["scene_state"]>();
function sceneEditor() {
  sceneDraft.value = clone(story.value!.scene_state!);
  open("scene");
}
function member(id?: string) {
  return story.value?.cast?.find((c) => c.id === id) ?? story.value!.card;
}
const viewed = computed(() => member(viewId.value));
watch(
  () => story.value?.id,
  () => {
    target.value = viewId.value = story.value?.cast?.[0]?.id || "";
    auto.value = false;
  },
);
function pick(id: string) {
  if (locked.value) return;
  viewId.value = target.value = id;
  auto.value = false;
  draft.value = draft.value.replace(/^@[^\s]*$/, "");
  input.value?.focus();
}
const info = ref({ title: "", user: "我", persona: "", card: "", opening: 0 });
const note = ref<Checkpoint>(),
  line = ref(-1),
  body = ref(""),
  peek = ref(false);
type AiTurn = { role: "user" | "assistant"; content: string };
const aiChat = ref<AiTurn[]>([]),
  aiDraft = ref<Card | null>(null),
  aiPreset = ref(0),
  aiInput = ref(""),
  aiBusy = ref(false),
  aiRules = ref("");
const emptyCard = (): Card => ({
  name: "",
  image: "",
  description: "",
  personality: "",
  first_mes: "",
  scenario: "",
  mes_example: "",
  alternate_greetings: [],
  book: [],
});
const chosen = computed(() =>
  index.value?.cards.find((x) => x.id === info.value.card),
);
const historyNote = computed(() => story.value?.checkpoints.at(-1));
const canCompress = computed(() => {
  const messages = story.value?.messages || [];
  let end = messages.length - 1;
  while (end >= 0 && messages[end].role !== "user") end--;
  return (
    (end < 0 ? messages.length - 1 : end) - (historyNote.value?.end || 0) >= 2
  );
});
const alertAction = ref<() => Promise<void>>(),
  alertText = ref("");
const names: Record<string, string> = {
  scene: "当前现场",
  new: "新建会话",
  aicar: "AI 创建角色",
  library: "角色库",
  card: "编辑角色",
  world: "全局世界书",
  preset: "模型与预设",
  profile: "会话设置",
  memory: "故事记忆",
  context: "上下文",
  lan: "设备与备份",
  edit: "编辑消息",
  branch: "创建剧情分支",
  confirm: "请确认",
  pair: "连接 VirChat",
  snapshot: "角色档案",
  history: "压缩记录",
  facts: "历史记忆",
};
function warn(e: unknown) {
  error.value = e instanceof Error ? e.message : String(e);
}
onErrorCaptured((e) => {
  warn(e);
  return false;
});
function open(name: string) {
  error.value = "";
  dialog.value = name;
  menu.value = false;
  if (name)
    nextTick(() => {
      if (panel.value) {
        panel.value.showModal();
        panel.value.scrollTop = 0;
      }
    });
  else panel.value?.close();
}
function close() {
  if (dialog.value !== "pair") open("");
}
function confirmAction(text: string, action: () => Promise<void>) {
  alertText.value = text;
  alertAction.value = action;
  open("confirm");
}
function scroll(force = true) {
  nextTick(() => {
    const el = log.value;
    if (el && (force || el.scrollHeight - el.scrollTop - el.clientHeight < 180))
      el.scrollTop = el.scrollHeight;
  });
}
async function sync(id?: string, jump = false) {
  const data: Index = await api("index");
  const same = story.value?.id;
  const key =
    [id, same ?? undefined, localStorage.getItem("story")].find((v) =>
      data.stories.some((x) => x.id === v),
    ) || data.stories[0]?.id;
  const next = key ? await api("story/" + key) : undefined;
  index.value = data;
  story.value = next;
  if (key) localStorage.setItem("story", key);
  if (key !== same) {
    draft.value = key ? sessionStorage.getItem("draft." + key) || "" : "";
    resize();
  }
  if (jump || key !== same) scroll();
}
let polling = false;
async function poll() {
  if (
    polling ||
    document.hidden ||
    controller.value ||
    dialog.value ||
    !index.value
  )
    return;
  polling = true;
  try {
    const data: Index = await api("index");
    if (dialog.value || controller.value) return;
    const found = data.stories.find((x) => x.id === story.value?.id);
    if (
      found?.rev !== story.value?.rev ||
      found?.busy !== story.value?.busy ||
      data.config.rev !== index.value.config.rev ||
      (!story.value && data.stories.length)
    ) {
      await sync(
        undefined,
        !log.value ||
          log.value.scrollHeight -
            log.value.scrollTop -
            log.value.clientHeight <
            160,
      );
    } else index.value = data;
  } catch (e) {
    warn(e);
  } finally {
    polling = false;
  }
}
async function init() {
  await sync();
  await reloadModels();
}
onMounted(() => {
  window.addEventListener("app-error", (e) => warn((e as CustomEvent).detail));
  window.addEventListener("pair", () => open("pair"));
  init().catch(warn);
  setInterval(poll, 3500);
});
async function login() {
  await api("login", { pin: pin.value });
  open("");
  await init();
}
function resize() {
  nextTick(() => {
    if (input.value) {
      input.value.style.height = "auto";
      input.value.style.height = Math.min(input.value.scrollHeight, 145) + "px";
    }
  });
}
watch(draft, () => {
  resize();
  if (story.value)
    sessionStorage.setItem("draft." + story.value.id, draft.value);
});
async function select(id: string) {
  if (controller.value) return;
  open("");
  await sync(id, true);
}
function start(c?: Card) {
  if (!index.value?.cards.length) return editCard();
  groupMode.value = false;
  castIds.value = [];
  scenario.value = "";
  const choice = c || index.value.cards[0];
  info.value = {
    card: choice.id!,
    title: "",
    user: "我",
    persona: "",
    opening: 0,
  };
  open("new");
}
async function create() {
  if (groupMode.value && !index.value?.group_enabled) {
    error.value = "请先重启 VirChat 服务并刷新页面，再创建群聊。";
    return;
  }
  const r = await api(
    "story",
    groupMode.value
      ? {
          ...info.value,
          mode: "group",
          cast: castIds.value,
          scenario: scenario.value,
        }
      : info.value,
  );
  await select(r.id);
}
function profile() {
  const s = story.value!;
  info.value = {
    title: s.title,
    user: s.user,
    persona: s.persona,
    card: "",
    opening: 0,
  };
  open("profile");
}
function editCard(c?: Card) {
  card.value = c
    ? clone(c)
    : {
        name: "",
        image: "",
        description: "",
        personality: "",
        first_mes: "",
        scenario: "",
        mes_example: "",
        alternate_greetings: [],
        book: [],
      };
  open("card");
}
async function importCard(e: Event) {
  const r = await upload(e, "card");
  if (r) editCard(r);
}
async function setAvatar(e: Event) {
  const r = await upload(e, "avatar");
  if (r) card.value!.image = r.image;
}
async function saveCard() {
  await api("card", card.value);
  await sync();
  open("library");
}
function aiStart() {
  if (!index.value?.cards.length) return editCard();
  aiChat.value = [];
  aiDraft.value = null;
  aiPreset.value = story.value?.preset ?? index.value.config.active;
  aiInput.value = "";
  if (!aiRules.value)
    api<{ rules: string }>("card/rules")
      .then((r) => (aiRules.value = r.rules))
      .catch(() => {});
  open("aicar");
}
async function aiSend() {
  const text = aiInput.value.trim();
  if (!text || aiBusy.value) return;
  aiInput.value = "";
  aiChat.value.push({ role: "user", content: text });
  aiBusy.value = true;
  try {
    const r: { reply: string; card: Card } = await api("card/ai", {
      preset: aiPreset.value,
      messages: aiChat.value,
      card: aiDraft.value,
    });
    aiDraft.value = r.card;
    aiChat.value.push({
      role: "assistant",
      content: r.reply || "已更新角色设定。",
    });
  } catch (e) {
    aiChat.value.pop();
    aiInput.value = text;
    warn(e);
  } finally {
    aiBusy.value = false;
    nextTick(() => {
      const el = document.querySelector(".ai-chat");
      if (el) el.scrollTop = el.scrollHeight;
    });
  }
}
function aiConfirm() {
  if (!aiDraft.value?.name.trim())
    return warn("请先让 AI 生成角色，并确认姓名不为空。");
  card.value = clone(aiDraft.value);
  card.value.id = undefined;
  card.value.rev = undefined;
  open("card");
}
function remove(kind: string, item: { id?: string; rev?: number }) {
  confirmAction(
    kind === "story"
      ? "永久删除这个会话的所有消息和记忆？"
      : "删除这张角色卡？已有会话保留独立快照。",
    async () => {
      await api(kind + "/" + item.id + "?rev=" + item.rev, undefined, "DELETE");
      await sync();
      open(kind === "card" ? "library" : "");
    },
  );
}
function settings(mode: string) {
  conf.value = clone(index.value!.config);
  ci.value = story.value?.preset ?? conf.value.active;
  open(mode);
  if (mode === "preset") reloadModels().catch(warn);
}
async function reloadModels() {
  const selected = await api("model-settings");
  catalog.value = selected;
  if (conf.value && !conf.value.hardware)
    conf.value.hardware = selected.default;
  models.value = await api("models");
}
async function saveSettings(key = "", provider = "") {
  const apply = dialog.value === "preset";
  if (apply) conf.value!.active = ci.value;
  await api("config", {
    ...conf.value,
    apply_model: apply,
    new_key: key,
    key_provider: provider,
  });
  if (key && catalog.value) catalog.value.providers[provider].configured = true;
  if (story.value && dialog.value === "preset")
    await edit("preset", { index: ci.value });
  else {
    await sync();
    open("");
  }
}
const pinned = ref("");
const changed = computed(
  () =>
    pinned.value !== (story.value?.pinned || []).join("\n") ||
    note.value?.summary !== (historyNote.value?.summary || "") ||
    note.value?.state !== (historyNote.value?.state || "") ||
    note.value?.facts.join("\n") !==
      (historyNote.value?.facts || []).join("\n"),
);
function memory() {
  pinned.value = (story.value?.pinned || []).join("\n");
  note.value = clone(
    historyNote.value || { end: 0, at: 0, state: "", summary: "", facts: [] },
  );
  open("memory");
}
async function edit(action: string, values: Record<string, unknown> = {}) {
  const s = story.value!;
  error.value = "";
  const r = await api("story/" + s.id + "/edit", {
    action,
    rev: s.rev,
    ...values,
  });
  await sync(r.id, action === "branch");
  open("");
}
function editLine(i: number, mode: string) {
  line.value = i;
  body.value =
    mode === "branch"
      ? story.value!.title + " · 分支"
      : story.value!.messages[i].text;
  open(mode);
}
function time(ms: number) {
  return new Date(ms).toLocaleTimeString("zh-CN", {
    hour: "2-digit",
    minute: "2-digit",
    hour12: false,
  });
}
function date(ms: number) {
  return new Date(ms).toLocaleDateString("zh-CN", {
    month: "short",
    day: "numeric",
  });
}
const writingTools = [
  { label: "动作", title: "插入动作描写", icon: Feather, pair: "**" },
  { label: "内心独白", title: "插入内心独白", icon: Cloud, pair: "【】" },
  { label: "台词", title: "插入台词", icon: Quote, pair: "“”" },
];
function wrapSelection(pair: string) {
  const el = input.value!;
  const from = el.selectionStart,
    to = el.selectionEnd;
  el.setRangeText(
    pair[0] + el.value.slice(from, to) + pair[1],
    from,
    to,
    "end",
  );
  draft.value = el.value;
  el.focus();
  el.setSelectionRange(from + 1, to + 1);
}
function keypress(e: KeyboardEvent) {
  if (
    e.key === "Enter" &&
    !e.isComposing &&
    !e.shiftKey &&
    matchMedia("(pointer:fine)").matches
  ) {
    e.preventDefault();
    generate("send").catch(warn);
  }
}
async function generate(mode: string) {
  if (!story.value || locked.value || (mode === "send" && !draft.value.trim()))
    return;
  const s = story.value;
  const text = mode === "send" ? draft.value.trim() : "";
  open("");
  const ctrl = (controller.value = new AbortController());
  speaking.value = auto.value ? "" : target.value;
  pending.value = text;
  stream.value = "";
  status.value = mode === "compress" ? "正在整理剧情…" : "正在连接模型…";
  scroll();
  try {
    const res = await request(
      "story/" + s.id + "/generate",
      {
        rev: s.rev,
        text,
        mode,
        target_id: auto.value ? "" : target.value,
        auto: auto.value,
        provider: current.value?.provider,
        model: current.value?.model,
      },
      "POST",
      ctrl.signal,
    );
    const reader = res.body!.pipeThrough(new TextDecoderStream()).getReader();
    let finished = false;
    let buf = "";
    while (true) {
      const { value, done } = await reader.read();
      if (done) break;
      buf += value;
      const chunks = buf.split("\n\n");
      buf = chunks.pop()!;
      for (const item of chunks) {
        const ev = JSON.parse(item.slice(6));
        if (ev.saved) draft.value = "";
        if (ev.error) throw Error(ev.error);
        if (ev.status) status.value = ev.status;
        if (ev.warning) error.value = ev.warning;
        if (ev.speaker_id) speaking.value = viewId.value = ev.speaker_id;
        if (ev.delta) stream.value += ev.delta;
        if (ev.done) {
          status.value = "";
          finished = true;
        }
      }
      scroll(false);
    }
    if (!finished) throw Error("连接中断，请重新检查会话。");
  } catch (e) {
    if (!ctrl.signal.aborted) warn(e);
  } finally {
    try {
      await sync(s.id);
    } finally {
      controller.value = undefined;
      pending.value = "";
      stream.value = "";
      status.value = "";
      scroll();
    }
  }
}
const waiting = computed(() => story.value?.messages.at(-1)?.role === "user");
</script>
<template>
  <div class="shell" :class="{ collapsed, menu }">
    <div class="shade" @click="menu = false"></div>
    <aside class="sidebar" v-if="index" :inert="!!controller">
      <header>
        <img src="/feather.svg" width="34" alt="" /><b>VirChat</b
        ><button
          title="收起侧栏"
          @click="
            menu = false;
            collapsed = true;
          "
        >
          <PanelLeft />
        </button>
      </header>
      <button class="primary new" @click="start()"><Plus />新建会话</button>
      <nav>
        <button @click="open('library')"><UsersRound />角色库</button>
        <button @click="settings('world')"><BookOpen />世界书</button>
        <button @click="settings('preset')">
          <SlidersHorizontal />模型与预设
        </button>
      </nav>
      <div class="sideheading">
        <span>最近会话</span
        ><button
          title="搜索会话"
          @click="
            peek = !peek;
            search = '';
          "
        >
          <Search />
        </button>
      </div>
      <input v-if="peek" placeholder="搜索角色或会话" v-model="search" />
      <div class="sessions">
        <button
          v-for="s in sessions"
          :key="s.id"
          :class="{ active: story?.id === s.id }"
          @click="select(s.id)"
        >
          <img :src="image(s.image)" alt="" />
          <div class="grow">
            <strong>{{ s.title }}</strong
            ><small>{{ s.name }}</small>
          </div>
          <small>{{ date(s.updated) }}</small>
        </button>
        <p class="hint" v-if="!sessions.length">暂无会话</p>
      </div>
      <footer>
        <button @click="open('lan')"><Smartphone />设备与备份</button>
        <div class="connection">
          <i :class="{ off: onlineName ? !onlineReady : !models.length }"></i>
          {{
            onlineName
              ? onlineName + (onlineReady ? " · 已配置" : " · 缺少密钥")
              : "Ollama " + (models.length ? "已连接" : "未连接")
          }}
          <button title="刷新模型" @click="init"><RefreshCw /></button>
        </div>
      </footer>
    </aside>
    <main v-if="index">
      <header class="bar">
        <button class="mobile" title="菜单" @click="menu = true">
          <Menu />
        </button>
        <button
          v-if="collapsed"
          class="desktop"
          title="打开侧栏"
          @click="collapsed = false"
        >
          <PanelLeft />
        </button>
        <button
          class="title grow"
          v-if="story"
          @click="profile"
          :disabled="locked"
        >
          <strong>{{ story.title }}</strong
          ><ChevronDown />
        </button>
        <span class="grow" v-else>VirChat</span>
        <button
          class="model"
          title="模型与预设"
          @click="settings('preset')"
          :disabled="locked"
        >
          <i
            :class="{
              off: onlineName
                ? !onlineReady
                : !models.includes(current?.model || ''),
            }"
          ></i>
          <b class="cloud-label" v-if="onlineName">在线</b
          ><span>{{ current?.model }}</span
          ><ChevronDown />
        </button>
        <button
          title="故事记忆"
          v-if="story"
          class="memory"
          @click="memory"
          :disabled="locked"
        >
          <NotebookPen /><span>故事记忆</span>
        </button>
        <button
          title="角色档案"
          v-if="story"
          class="narrow"
          @click="open('snapshot')"
        >
          <UserRound />
        </button>
        <button
          title="切换角色侧栏"
          class="wide"
          v-if="story"
          @click="portrait = !portrait"
        >
          <PanelRight />
        </button>
      </header>
      <div v-if="!story" class="empty">
        <img src="/feather.svg" width="68" alt="" />
        <h2>开始一段新故事</h2>
        <button class="primary" @click="start()">选择角色</button>
      </div>
      <div class="stage" v-else>
        <div class="conversation">
          <section class="messages" ref="log">
            <div class="page">
              <div class="divider">
                <span></span><Sparkles />故事开始<span></span>
              </div>
              <div v-for="(m, i) in story.messages" :key="i">
                <article class="line" :class="m.role">
                  <img
                    v-if="m.role === 'assistant'"
                    :src="image(member(m.speaker_id).image)"
                    :class="{ selectable: story.cast }"
                    @click="m.speaker_id && pick(m.speaker_id)"
                    alt=""
                  />
                  <div v-else class="me"><UserRound /></div>
                  <div class="grow">
                    <div class="by">
                      <b>{{
                        m.role === "assistant"
                          ? member(m.speaker_id).name
                          : story.user +
                            (m.target_ids?.length
                              ? " → " + member(m.target_ids[0]).name
                              : "")
                      }}</b
                      ><time>{{ time(m.at) }}</time>
                    </div>
                    <LineText :text="m.text" />
                    <div
                      class="tools"
                      :class="{ last: i === story.messages.length - 1 }"
                      :inert="!!locked"
                    >
                      <template v-if="m.versions.length > 1">
                        <button
                          title="上一版"
                          @click="
                            edit('version', {
                              index: i,
                              version: m.selected - 1,
                            })
                          "
                        >
                          <ChevronLeft />
                        </button>
                        {{ m.selected + 1 }} / {{ m.versions.length }}
                        <button
                          title="下一版"
                          @click="
                            edit('version', {
                              index: i,
                              version: m.selected + 1,
                            })
                          "
                        >
                          <ChevronRight />
                        </button>
                      </template>
                      <button
                        v-if="
                          i === story.messages.length - 1 &&
                          m.role === 'assistant'
                        "
                        title="重新生成"
                        @click="generate('retry')"
                      >
                        <RefreshCw />
                      </button>
                      <button title="编辑消息" @click="editLine(i, 'edit')">
                        <Pencil />
                      </button>
                      <button title="创建分支" @click="editLine(i, 'branch')">
                        <GitBranch />
                      </button>
                      <button
                        title="删除消息"
                        @click="
                          confirmAction(
                            '删除这条消息并回退受影响的记忆？',
                            () => edit('delete', { index: i }),
                          )
                        "
                      >
                        <Trash2 />
                      </button>
                      <button
                        v-if="
                          i === story.messages.length - 1 &&
                          m.role === 'assistant'
                        "
                        @click="generate('continue')"
                      >
                        <ChevronsRight />续写
                      </button>
                    </div>
                  </div>
                </article>
                <div class="divider" v-if="i + 1 === story.preview.archived">
                  <span></span>已整理为前情提要<span></span>
                </div>
              </div>
              <p v-if="!story.messages.length" class="hint">
                写下第一句台词或动作，开启故事。
              </p>
              <article class="line user" v-if="pending">
                <div class="me"><UserRound /></div>
                <div class="grow">
                  <div class="by">{{ story.user }}</div>
                  <LineText :text="pending" />
                </div>
              </article>
              <article v-if="stream || status || story.busy" class="line">
                <img :src="image(member(speaking).image)" alt="" />
                <div class="grow">
                  <div class="by">
                    {{
                      story.cast && !speaking ? "群聊" : member(speaking).name
                    }}
                  </div>
                  <small
                    v-if="stream && status === '正在记录现场…'"
                    class="hint"
                    >{{ status }}</small
                  ><LineText v-if="stream" :text="stream" /><span
                    v-else
                    class="hint pulse"
                    >{{ status || "其他设备正在生成…" }}</span
                  >
                </div>
              </article>
            </div>
          </section>
          <div class="dock">
            <div class="composer">
              <div class="cast-strip" v-if="story.cast">
                <button
                  v-for="c in story.cast"
                  :key="c.id"
                  :disabled="locked"
                  :aria-pressed="!auto && target === c.id"
                  @click="pick(c.id)"
                >
                  <img :src="image(c.image)" alt="" />{{ c.name }}
                </button>
                <button
                  :disabled="locked"
                  :aria-pressed="auto"
                  @click="auto = !auto"
                >
                  自动接话
                </button>
                <button
                  :disabled="locked"
                  :aria-pressed="story.directed !== false"
                  title="根据性格和近期事件规划回应，每次增加一次模型调用"
                  @click="
                    edit('direction', { enabled: story.directed === false })
                  "
                >
                  表演导演
                </button>
                <button
                  v-if="index?.laya_available || story.laya"
                  :disabled="locked"
                  :aria-pressed="!!story.laya"
                  title="实验功能 · CPU 辅助选人，简单寒暄可跳过表演导演。首次使用需加载模型。"
                  @click="edit('laya', { enabled: !story.laya })"
                >
                  Laya 辅助
                </button>
                <button :disabled="locked" @click="sceneEditor">现场</button>
                <button
                  v-if="story.messages.length && !waiting"
                  :disabled="locked"
                  @click="generate('next')"
                >
                  接一句
                </button>
              </div>
              <div
                class="cast-strip"
                v-if="story.cast && /^@[^\s]*$/.test(draft)"
              >
                <button
                  v-for="c in story.cast.filter((c) =>
                    c.name.startsWith(draft.slice(1)),
                  )"
                  @click="pick(c.id)"
                >
                  @{{ c.name }}
                </button>
              </div>
              <textarea
                ref="input"
                v-model="draft"
                :placeholder="
                  waiting && !locked
                    ? '上一条消息还没有回复'
                    : story.cast
                      ? auto
                        ? '自动选择一人回应…'
                        : '发给 ' + member(target).name + '，输入 @ 切换…'
                      : '写下你的回应…'
                "
                rows="2"
                :disabled="!!locked || waiting"
                @keydown="keypress"
              ></textarea>
              <div class="row">
                <button
                  v-for="tool in writingTools"
                  :key="tool.label"
                  :title="tool.title"
                  class="writing-tool"
                  @mousedown.prevent
                  @click="wrapSelection(tool.pair)"
                  :disabled="!!locked || waiting"
                >
                  <component :is="tool.icon" />{{ tool.label }}
                </button>
                <div class="grow"></div>
                <small class="shortcut">Shift + Enter 换行</small>
                <button
                  v-if="controller"
                  class="send"
                  title="停止生成"
                  @click="controller.abort()"
                >
                  <Square />
                </button>
                <button
                  v-else-if="waiting"
                  :disabled="locked"
                  class="primary"
                  @click="generate('answer')"
                >
                  <RefreshCw />重新请求
                </button>
                <button
                  v-else
                  title="发送"
                  class="send"
                  :disabled="locked || !draft.trim()"
                  @click="generate('send')"
                >
                  <SendHorizontal />
                </button>
              </div>
            </div>
            <button class="meter" @click="open('context')" :disabled="!!locked">
              <Activity /> 上下文
              <span class="track"
                ><b
                  :style="{
                    width:
                      Math.min(
                        100,
                        (story.preview.used / (current?.ctx || 8192)) * 100,
                      ) + '%',
                  }"
                ></b></span
              >约 {{ story.preview.used.toLocaleString() }} /
              {{ current?.ctx.toLocaleString() }} tokens <ChevronUp />
            </button>
          </div>
        </div>
        <aside class="portrait" v-if="portrait">
          <div
            class="cover"
            :class="{ blank: !viewed.image }"
            :style="{
              'background-image': 'url(' + image(viewed.image) + ')',
            }"
          >
            <div class="coverinfo">
              <div v-if="story.cast" class="cast-strip">
                <button
                  v-for="c in story.cast"
                  :aria-pressed="viewId === c.id"
                  @click="viewId = c.id"
                >
                  {{ c.name }}
                </button>
              </div>
              <h2>{{ viewed.name }}</h2>
              <p>{{ viewed.description || viewed.personality }}</p>
              <button @click="open('snapshot')">
                <BookMarked />角色档案<ChevronRight />
              </button>
            </div>
          </div>
          <button class="summary" @click="memory" :disabled="!!locked">
            <div class="row"><ScrollText />人物现状<ChevronRight /></div>
            <p>
              {{
                story.scene_state?.characters[viewId] ||
                historyNote?.state ||
                story.scenario ||
                viewed.scenario ||
                "暂未记录"
              }}
            </p>
          </button>
        </aside>
      </div>
    </main>
    <div class="empty" v-else>
      <img src="/feather.svg" width="60" alt="" />VirChat
    </div>
    <div class="toast" v-if="error && !dialog" role="alert">
      {{ error }}<button @click="error = ''"><X /></button>
    </div>
    <dialog ref="panel" @cancel.prevent="close" @click.self="close">
      <section class="sheet" v-if="dialog">
        <header>
          <h2>{{ names[dialog] }}</h2>
          <button v-if="dialog !== 'pair'" title="关闭" @click="close">
            <X />
          </button>
        </header>
        <div v-if="error" class="problem" role="alert">{{ error }}</div>
        <div class="form" v-if="dialog === 'pair'">
          <p>在电脑本机打开 VirChat 的「设备与备份」，输入 8 位配对码。</p>
          <input
            inputmode="numeric"
            maxlength="8"
            v-model="pin"
            @keydown.enter="login"
            placeholder="配对码"
          /><button class="primary" @click="login">连接</button>
        </div>
        <div class="form" v-else-if="dialog === 'confirm'">
          <p>{{ alertText }}</p>
          <button class="primary" @click="alertAction?.()">确认</button>
        </div>
        <template v-else-if="index">
          <div class="form" v-if="dialog === 'new' || dialog === 'profile'">
            <div v-if="dialog === 'new'" class="cast-strip">
              <button :aria-pressed="!groupMode" @click="groupMode = false">
                单聊</button
              ><button :aria-pressed="groupMode" @click="groupMode = true">
                <UsersRound />新建群聊
              </button>
            </div>
            <template v-if="dialog === 'new' && groupMode">
              <small>选择 2–4 位角色 · 已选 {{ castIds.length }} 位</small>
              <div class="cast-strip">
                <button
                  v-for="c in index.cards"
                  :aria-pressed="castIds.includes(c.id!)"
                  :disabled="castIds.length >= 4 && !castIds.includes(c.id!)"
                  @click="
                    castIds.includes(c.id!)
                      ? castIds.splice(castIds.indexOf(c.id!), 1)
                      : castIds.push(c.id!)
                  "
                >
                  <img :src="image(c.image)" alt="" />{{ c.name }}
                </button>
              </div>
              <label
                >公共开场<textarea
                  rows="3"
                  maxlength="2000"
                  v-model="scenario"
                  placeholder="时间、地点，以及每个人正在做什么…"
                ></textarea>
              </label>
              <small
                >由你先发言。当前模型会规划角色反应并更新现场。表演导演默认开启，每次回复多一次模型调用，可在输入框上方关闭。</small
              >
            </template>
            <template v-else-if="dialog === 'new'">
              <label
                >选择角色<select v-model="info.card" @change="info.opening = 0">
                  <option v-for="c in index.cards" :value="c.id">
                    {{ c.name }}
                  </option>
                </select></label
              >
              <label v-if="chosen?.alternate_greetings.length"
                >开场白<select v-model="info.opening">
                  <option
                    v-for="(msg, i) in [
                      chosen.first_mes,
                      ...chosen.alternate_greetings,
                    ].filter((x) => x.trim())"
                    :value="i"
                  >
                    {{ msg.slice(0, 42) }}
                  </option>
                </select></label
              >
              <p class="hint">
                新会话独立保存角色档案和世界书，不继承其他故事的记忆。
              </p>
            </template>
            <label
              >会话名称<input
                v-model="info.title"
                :placeholder="
                  dialog === 'new' && groupMode
                    ? '默认使用成员名字'
                    : chosen?.name
                "
                maxlength="80"
            /></label>
            <label>你的名字<input v-model="info.user" maxlength="64" /></label>
            <label
              >你在故事中的身份<textarea
                v-model="info.persona"
                rows="3"
                placeholder="你与角色的关系、背景和偏好"
              ></textarea>
            </label>
            <button
              v-if="dialog === 'new'"
              class="primary"
              :disabled="groupMode && castIds.length < 2"
              @click="create"
            >
              开始故事
            </button>
            <div class="row" v-else-if="story">
              <button class="danger" @click="remove('story', story)">
                <Trash2 />删除会话
              </button>
              <div class="grow"></div>
              <button class="primary" @click="edit('profile', { ...info })">
                保存
              </button>
            </div>
          </div>
          <div
            v-else-if="dialog === 'scene' && sceneDraft && story"
            class="form"
          >
            <p v-if="story.scenario">开场 · {{ story.scenario }}</p>
            <label
              >时间<input v-model="sceneDraft.time" maxlength="80"
            /></label>
            <label
              >地点<input v-model="sceneDraft.location" maxlength="160"
            /></label>
            <label
              v-for="c in [
                { id: 'user', name: story.user },
                ...(story.cast || []),
              ]"
              >{{ c.name
              }}<textarea
                rows="2"
                maxlength="240"
                placeholder="用一句话描述位置和动作"
                v-model="sceneDraft.characters[c.id]"
              ></textarea>
            </label>
            <button
              class="primary"
              @click="edit('scene', { scene: sceneDraft })"
            >
              保存现场
            </button>
          </div>
          <div v-else-if="dialog === 'aicar'" class="form ai-form">
            <p class="hint">
              先用自然语言描述你想要的角色，AI 会按 VirChat
              的设定规则生成各部分。可继续对话反复调整整体或某一项，确认后再正式创建。
            </p>
            <label
              >生成模型<select v-model.number="aiPreset">
                <option
                  v-for="(p, i) in index.config.presets"
                  :key="i"
                  :value="i"
                >
                  {{ p.name }} ·
                  {{ p.provider === "local" ? p.model : p.cloud_model }}
                </option>
              </select></label
            >
            <details class="ai-rules">
              <summary>查看角色设定规则（AI 遵循的规范）</summary>
              <pre>{{ aiRules || "加载中…" }}</pre>
            </details>
            <div class="ai-chat">
              <div v-if="!aiChat.length" class="hint">
                例如：写一个冷峻寡言、擅长痕迹检验的刑侦女法医，和我是在旧案里认识的，开场在深夜的停尸间。
              </div>
              <div
                v-for="(turn, i) in aiChat"
                :key="i"
                class="ai-turn"
                :class="turn.role"
              >
                <b>{{ turn.role === "user" ? "你" : "AI" }}</b>
                <span>{{ turn.content }}</span>
              </div>
              <div v-if="aiBusy" class="hint">正在生成角色设定…</div>
            </div>
            <template v-if="aiDraft && aiDraft.name">
              <details class="ai-card" open>
                <summary>角色设定草稿 · {{ aiDraft.name }}</summary>
                <label
                  >姓名<input v-model="aiDraft.name" maxlength="64"
                /></label>
                <label
                  >人物背景<textarea
                    v-model="aiDraft.description"
                    rows="3"
                  ></textarea>
                </label>
                <label
                  >性格与说话习惯<textarea
                    v-model="aiDraft.personality"
                    rows="3"
                  ></textarea>
                </label>
                <label
                  >初始情境<textarea
                    v-model="aiDraft.scenario"
                    rows="2"
                  ></textarea>
                </label>
                <label
                  >开场白<textarea
                    v-model="aiDraft.first_mes"
                    rows="4"
                  ></textarea>
                </label>
                <label
                  >示例对话<textarea
                    v-model="aiDraft.mes_example"
                    rows="3"
                  ></textarea>
                </label>
                <details>
                  <summary>角色世界书 · {{ aiDraft.book.length }}</summary>
                  <Book v-model="aiDraft.book" />
                </details>
              </details>
            </template>
            <div class="ai-compose">
              <textarea
                v-model="aiInput"
                rows="2"
                placeholder="描述角色，或要求修改某一项，如“把开场白换成雨天的街头”"
                :disabled="aiBusy"
                @keydown.enter.exact.prevent="aiSend"
              ></textarea>
              <button
                class="primary"
                :disabled="aiBusy || !aiInput.trim()"
                @click="aiSend"
              >
                发送
              </button>
            </div>
            <div class="actions">
              <button class="soft" @click="aiStart">清空重来</button>
              <button
                class="primary"
                :disabled="!aiDraft?.name?.trim()"
                @click="aiConfirm"
              >
                确认并继续编辑
              </button>
            </div>
          </div>
          <div v-else-if="dialog === 'library'" class="form">
            <div class="row">
              <button class="primary" @click="editCard()">
                <Plus />创建角色</button
              ><button class="soft" @click="aiStart"><Sparkles />AI 创建</button
              ><label class="soft"
                ><FileUp />导入 PNG / JSON<input
                  hidden
                  type="file"
                  accept=".json,.png"
                  @change="importCard"
              /></label>
            </div>
            <div v-for="c in index.cards" class="row library">
              <img :src="image(c.image)" alt="" />
              <div class="grow">
                <b>{{ c.name }}</b
                ><small>{{ c.description }}</small>
              </div>
              <button title="编辑角色" @click="editCard(c)"><Pencil /></button
              ><button class="soft" @click="start(c)">新会话</button>
            </div>
          </div>
          <div v-else-if="dialog === 'card' && card" class="form">
            <div class="row library">
              <img :src="image(card.image)" alt="" /><label class="soft"
                ><ImagePlus />选择图片<input
                  type="file"
                  accept="image/jpeg,image/png,image/webp"
                  hidden
                  @change="setAvatar"
              /></label>
              <template v-if="card.id"
                ><a
                  v-for="ext in ['json', 'png']"
                  :href="'/api/export/' + card.id + '/' + ext"
                  :download="card.name + '.' + ext"
                  ><Download />{{ ext.toUpperCase() }}</a
                ></template
              >
            </div>
            <p class="hint">
              修改只影响新会话，支持
              <span v-pre>{{ char }} 和 {{ user }}</span> 变量。
            </p>
            <label>角色姓名<input v-model="card.name" maxlength="64" /></label>
            <label
              >人物背景<textarea v-model="card.description" rows="4"></textarea>
            </label>
            <label
              >性格与说话习惯<textarea
                v-model="card.personality"
                rows="3"
              ></textarea>
            </label>
            <label
              >初始情境<textarea v-model="card.scenario" rows="3"></textarea>
            </label>
            <label
              >开场白<textarea v-model="card.first_mes" rows="4"></textarea>
            </label>
            <div class="row" v-for="(_, i) in card.alternate_greetings">
              <textarea
                v-model="card.alternate_greetings[i]"
                rows="3"
              ></textarea
              ><button
                title="移除开场白"
                @click="card.alternate_greetings.splice(i, 1)"
              >
                <Trash2 />
              </button>
            </div>
            <button class="soft" @click="card.alternate_greetings.push('')">
              <Plus />备选开场白
            </button>
            <label
              >示例对话<textarea v-model="card.mes_example" rows="3"></textarea>
            </label>
            <details>
              <summary>角色世界书 · {{ card.book.length }}</summary>
              <Book v-model="card.book" />
            </details>
            <div class="actions">
              <button
                v-if="card.id"
                class="danger"
                @click="remove('card', card)"
              >
                删除角色</button
              ><button
                class="primary"
                :disabled="!card.name.trim()"
                @click="saveCard"
              >
                保存角色
              </button>
            </div>
          </div>
          <div v-else-if="dialog === 'world' && conf" class="form">
            <p class="hint">
              全局条目将复制到每个新故事。角色专属条目在「角色库」中编辑。
            </p>
            <Book v-model="conf.book" />
            <div class="actions">
              <button class="primary" @click="saveSettings()">
                保存世界书
              </button>
            </div>
          </div>
          <template v-else-if="dialog === 'preset' && conf">
            <ModelPanel
              v-if="catalog"
              v-model:config="conf"
              v-model:active="ci"
              v-model:settings="catalog"
              :models="models"
              @reload="reloadModels"
              @save="saveSettings"
            />
            <p class="hint" v-else>正在读取配置…</p>
          </template>
          <div v-else-if="dialog === 'lan'" class="form">
            <template v-if="index.lan"
              ><img class="qr" src="/api/qr" alt="局域网地址二维码" /><b
                style="text-align: center"
                >{{ index.lan }}</b
              >
              <p class="hint">
                在同一可信局域网内扫描二维码。连接使用
                HTTP，请勿映射到公网。重启服务会重置配对码并让已连接设备重新配对。
              </p></template
            >
            <p v-else>当前仅本机可用。</p>
            <template v-if="index.pin"
              ><div v-if="index.lan" class="box">
                本次配对码　<b style="letter-spacing: 4px">{{ index.pin }}</b>
              </div>
              <a class="soft" href="/api/backup" download
                ><HardDriveDownload />下载完整备份</a
              >
              <p class="hint">
                恢复时先关闭服务，在保留原 data 目录副本后，将备份解压到新的
                data 目录。
              </p></template
            >
          </div>
          <template v-else-if="story">
            <div class="form" v-if="dialog === 'memory' && note">
              <div class="row">
                <span class="grow hint"
                  >已整理 {{ note.end }} /
                  {{ story.messages.length }} 条原文</span
                ><button @click="open('history')"><History />压缩记录</button>
              </div>
              <label
                >前情提要<textarea
                  v-model="note.summary"
                  rows="5"
                  placeholder="压缩后自动整理关键经历和未解决的约定。"
                ></textarea>
              </label>
              <label
                >人物现状<textarea
                  v-model="note.state"
                  rows="5"
                  :placeholder="
                    viewed.scenario ||
                    '压缩时，用一段自然的文字更新角色所处的情境和心境。'
                  "
                ></textarea>
              </label>
              <label
                >本段历史记忆（每行一条）<textarea
                  :value="note.facts.join('\n')"
                  @input="
                    note.facts = (
                      $event.target as HTMLTextAreaElement
                    ).value.split('\n')
                  "
                  rows="3"
                ></textarea>
              </label>
              <label
                >固定记忆（每行一条，始终保留）<textarea
                  v-model="pinned"
                  rows="2"
                  placeholder="仅当前会话有效。编辑历史或压缩时不会被改写。"
                ></textarea>
              </label>
              <p class="hint">
                使用
                {{ current?.summary_model || current?.model }}
                在本地分段总结，再合并精简。原文全部保留，追问时会从本会话找回相关原话。
                <span v-if="changed">请先保存修改。</span>
                <span v-else-if="!canCompress"
                  >保留最近一轮后，还需至少两条旧消息才能压缩。</span
                >
              </p>
              <div class="actions">
                <button
                  class="soft"
                  @click="generate('compress')"
                  :disabled="!!locked || changed || !canCompress"
                >
                  <Layers />立即压缩</button
                ><button
                  class="primary"
                  @click="edit('note', { ...note, pinned: pinned.split('\n') })"
                >
                  保存记忆
                </button>
              </div>
            </div>
            <div class="form" v-if="dialog === 'history'">
              <div class="row">
                <button @click="memory"><ArrowLeft />故事记忆</button>
                <div class="grow"></div>
                <button
                  class="danger"
                  v-if="historyNote"
                  @click="
                    confirmAction('撤销最近一版记录？聊天原文不受影响。', () =>
                      edit('rollback'),
                    )
                  "
                >
                  <Undo2 />回退一版
                </button>
              </div>
              <p class="hint" v-if="!historyNote">暂时没有压缩记录</p>
              <article
                class="box"
                v-for="(cp, i) in [...story.checkpoints].reverse()"
              >
                <b
                  >截至第 {{ cp.end }} 条 · {{ date(cp.at) }}
                  {{ time(cp.at) }}</b
                >
                <details v-if="cp.segments?.length" class="segment-history">
                  <summary>查看分段摘要</summary>
                  <small>本地模型 · {{ cp.model }}</small>
                  <div v-for="part in cp.segments" :key="part.start">
                    <b
                      >第 {{ part.start + 1
                      }}{{
                        part.end > part.start + 1 ? "–" + part.end : ""
                      }}
                      条</b
                    >
                    <p>{{ part.summary }}</p>
                    <div v-if="part.pending?.length" class="hint">
                      当时待办 · {{ part.pending.join("；") }}
                    </div>
                  </div>
                </details>
                <b v-if="cp.segments?.length">合并后的前情提要</b>
                <p>{{ cp.summary }}</p>
                <p>{{ cp.state }}</p>
                <p v-for="f in cp.facts">· {{ f }}</p>
                <button
                  v-if="cp.facts.length"
                  @click="
                    line = story.checkpoints.length - i - 1;
                    body = cp.facts.join('\n');
                    open('facts');
                  "
                >
                  编辑这段历史记忆
                </button>
              </article>
            </div>
            <div class="form" v-if="dialog === 'facts'">
              <label
                >历史记忆（每行一条）<textarea
                  rows="7"
                  v-model="body"
                ></textarea>
              </label>
              <button
                class="primary"
                @click="edit('facts', { index: line, facts: body.split('\n') })"
              >
                保存修改
              </button>
            </div>
            <div class="form" v-if="dialog === 'edit' || dialog === 'branch'">
              <textarea
                v-if="dialog === 'edit'"
                rows="9"
                v-model="body"
              ></textarea
              ><label v-else>新分支名称<input v-model="body" /></label>
              <p class="hint">
                {{
                  dialog === "edit"
                    ? "将回退覆盖这条消息的压缩记录，并保留后续原文。"
                    : "复制截至这条消息的对话和有效记忆，之后两条故事线独立发展。"
                }}
              </p>
              <button
                class="primary"
                :disabled="!body.trim()"
                @click="
                  edit(dialog === 'edit' ? 'rewrite' : 'branch', {
                    index: line,
                    title: body,
                    text: body,
                  })
                "
              >
                确认
              </button>
            </div>
            <div class="form" v-if="dialog === 'snapshot'">
              <img
                v-if="viewed.image"
                class="snapshot"
                :src="image(viewed.image)"
                alt=""
              />
              <h2>{{ viewed.name }}</h2>
              <p
                v-for="part in [
                  viewed.description,
                  viewed.personality,
                  viewed.scenario,
                  viewed.mes_example,
                ].filter(Boolean)"
              >
                {{ part }}
              </p>
              <details>
                <summary>本会话世界书 · {{ viewed.book.length }}</summary>
                <article v-for="entry in viewed.book" class="box">
                  <b>{{ entry.name || entry.keys.join("、") }}</b>
                  <p>{{ entry.content }}</p>
                </article>
              </details>
              <p class="hint">
                这是开档时的快照，可在角色库中修改新会话使用的设定。
              </p>
            </div>
            <div class="form" v-if="dialog === 'context'">
              <b
                >当前估算 {{ story.preview.used }} /
                {{ current?.ctx }} tokens</b
              >
              <div v-for="(n, k) in story.preview.parts" class="row budget">
                <span>{{ k }}</span>
                <div class="track grow">
                  <b
                    :style="{
                      width:
                        Math.min(100, (n / (current?.ctx || 8192)) * 100) + '%',
                    }"
                  ></b>
                </div>
                {{ n }}
              </div>
              <p class="hint">
                按字符估算，模板与分词会带来误差。为回复预留
                {{ current?.output }} tokens。发送时超过预算会自动整理旧对话。
              </p>
              <p v-if="story.stats.laya">
                Laya ·
                {{
                  story.stats.laya.failed
                    ? "不可用，使用原流程"
                    : story.stats.laya.ms +
                      " ms" +
                      (story.stats.laya.selected ? " · 已选人" : "") +
                      (story.stats.laya.quick
                        ? " · 跳过表演导演"
                        : " · 保留原回复流程")
                }}
              </p>
              <p v-if="story.stats.input">
                上次实际输入 {{ story.stats.input }}，生成
                {{ story.stats.output }} tokens · {{ story.stats.model }}
              </p>
              <details v-if="story.last_prompt.length">
                <summary>上次实际发送的提示词</summary>
                <pre>{{ JSON.stringify(story.last_prompt, null, 2) }}</pre>
              </details>
              <details>
                <summary>当前上下文预览</summary>
                <pre>{{ JSON.stringify(story.preview.messages, null, 2) }}</pre>
              </details>
            </div>
          </template>
        </template>
      </section>
    </dialog>
  </div>
</template>
