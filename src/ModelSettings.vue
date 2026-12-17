<script setup lang="ts">
import { computed, ref, watch } from "vue";
import {
  Cloud,
  Cpu,
  Check,
  LockKeyhole,
  Plus,
  RefreshCw,
  Trash2,
  Gauge,
} from "lucide-vue-next";
import { api, type Index, type ModelSettings, type Parameters } from "./api";

const props = defineProps<{ models: string[] }>();
const settings = defineModel<ModelSettings>("settings", { required: true });
const config = defineModel<Index["config"]>("config", { required: true });
const active = defineModel<number>("active", { required: true });
const emit = defineEmits<{
  save: [key: string, provider: string];
  reload: [];
}>();
const p = computed(() => config.value.presets[active.value]);
const hardware = computed(() => settings.value.profiles[config.value.hardware]);
const rec = computed(() => hardware.value?.models[p.value.model]);
const online = computed(() => p.value.provider !== "local");
const vendor = computed(() => settings.value.providers[p.value.provider]);
const useRecommended = computed(
  () => !online.value && p.value.recommended && !!rec.value,
);
const secret = ref(""),
  deleting = ref(false);
const lastProvider = computed(() =>
  p.value.provider === "local" ? p.value.last_provider : p.value.provider,
);
const suggested = computed(() => vendor.value?.models || []);
const custom = ref(false);
const valid = computed(
  () =>
    p.value.name.trim() &&
    (online.value
      ? p.value.cloud_model.trim() &&
        (secret.value.trim() || vendor.value?.configured)
      : props.models.includes(p.value.model)),
);
watch(
  [active, () => p.value.provider],
  () => {
    secret.value = "";
    deleting.value = false;
    custom.value =
      online.value && !suggested.value.includes(p.value.cloud_model);
  },
  { immediate: true, flush: "sync" },
);

function choose(id: string) {
  if (id === p.value.provider) return;
  const old = lastProvider.value;
  p.value.last_provider = old;
  p.value.provider = id;
  if (id !== "local") {
    if (id !== old || !p.value.cloud_model)
      p.value.cloud_model = suggested.value[0];
    custom.value = !suggested.value.includes(p.value.cloud_model);
  }
}
function modelChoice(e: Event) {
  const str = (e.target as HTMLSelectElement).value;
  custom.value = !str;
  p.value.cloud_model = str;
}
function copyPreset() {
  active.value =
    config.value.presets.push({ ...p.value, name: p.value.name + " · 副本" }) -
    1;
}
async function removeKey() {
  const id = p.value.provider;
  await api("provider/" + id + "/key", undefined, "DELETE");
  settings.value.providers[id].configured = false;
  deleting.value = false;
}
function submit() {
  if (!valid.value) return;
  emit("save", online.value ? secret.value.trim() : "", p.value.provider);
}
function display(field: keyof Parameters) {
  return useRecommended.value ? rec.value![field] : p.value[field];
}
</script>

<template>
  <div class="form model-settings">
    <div class="row">
      <select v-model="active" aria-label="对话预设">
        <option v-for="(opt, i) in config.presets" :value="i">
          {{ opt.name }}
        </option>
      </select>
      <button class="soft" @click="copyPreset"><Plus />复制预设</button>
    </div>
    <div class="switcher">
      <button :aria-pressed="!online" @click="choose('local')">
        <Cpu />本地 Ollama
      </button>
      <button :aria-pressed="online" @click="choose(lastProvider)">
        <Cloud />在线 API
      </button>
    </div>

    <template v-if="!online">
      <div class="row">
        <label class="grow"
          >本地模型
          <select v-model="p.model" aria-label="本地模型">
            <option v-if="!models.includes(p.model)" :value="p.model" disabled>
              {{ p.model }} · 未安装
            </option>
            <option v-for="m in models" :value="m">{{ m }}</option>
          </select>
        </label>
        <button
          class="soft reload"
          title="重新读取模型与配置文件"
          @click="emit('reload')"
        >
          <RefreshCw />
        </button>
      </div>
      <p class="problem" v-if="!models.length">
        未发现可用的本地模型，请启动 Ollama 后刷新，或选择在线 API。
      </p>
      <label
        >本机配置预设
        <select v-model="config.hardware" aria-label="本机配置预设">
          <option v-if="!hardware" :value="config.hardware" disabled>
            请选择配置
          </option>
          <option v-for="(h, id) in settings.profiles" :value="id">
            {{ h.name }} · {{ h.gpu }} {{ h.vram_gb }}GB / {{ h.ram_gb }}GB 内存
          </option>
        </select>
      </label>
      <p v-if="settings.error" class="problem">{{ settings.error }}</p>
      <div class="recommend" :class="{ on: useRecommended }">
        <label class="check"
          ><input type="checkbox" v-model="p.recommended" />使用推荐参数<span
            class="grow"
          ></span
          ><Gauge
        /></label>
        <p class="hint" v-if="!rec">
          配置文件里没有这个模型的推荐值，将沿用手动参数。
        </p>
        <template v-else-if="useRecommended">
          <p>{{ rec.note }}</p>
          <p class="hint" v-if="rec.sample">
            本机短样本 · {{ rec.sample.ctx }} 窗口 ·
            {{ rec.sample.gpu_percent }}% GPU 分配 ·
            {{ rec.sample.tokens_per_second }} tokens/s（{{
              rec.sample.reply_tokens
            }}
            tokens）
          </p>
        </template>
        <p v-else class="hint">
          勾选后，切换本地模型会自动套用推荐值。取消即可恢复手动设置。
        </p>
      </div>
    </template>
    <template v-else>
      <label
        >API 厂商
        <select
          aria-label="API 厂商"
          :value="p.provider"
          @change="choose(($event.target as HTMLSelectElement).value)"
        >
          <option v-for="(v, id) in settings.providers" :value="id">
            {{ v.name }}{{ v.configured ? " · 已配置" : "" }}
          </option>
        </select>
      </label>
      <div v-if="vendor" class="recommend">
        <div class="row">
          <LockKeyhole /><b class="grow">API Key</b
          ><span class="status" v-if="vendor.configured"><Check />已保存</span>
          <button
            v-if="settings.local && vendor.configured"
            title="删除厂商密钥"
            @click="deleting = !deleting"
          >
            <Trash2 />
          </button>
        </div>
        <div v-if="deleting" class="row">
          <span class="hint grow">所有使用该厂商的预设都将停用。</span
          ><button @click="deleting = false">取消</button
          ><button class="danger" @click="removeKey">确认删除</button>
        </div>
        <input
          v-if="settings.local"
          :key="p.provider"
          v-model="secret"
          type="password"
          aria-label="API Key"
          autocomplete="new-password"
          autocorrect="off"
          spellcheck="false"
          :placeholder="
            vendor.configured
              ? '留空继续使用，输入新密钥可替换'
              : '粘贴该厂商的 API Key'
          "
        />
        <p class="hint">
          {{
            settings.local
              ? "密钥由 Windows 在本机加密保存，不随备份导出。"
              : "请在电脑 127.0.0.1 页面管理密钥，手机可使用已配置的厂商。"
          }}
        </p>
        <small>{{ vendor.base }}</small>
      </div>
      <label
        >在线模型
        <select
          aria-label="在线模型"
          :value="custom ? '' : p.cloud_model"
          @change="modelChoice"
        >
          <option v-for="(m, i) in suggested" :value="m">
            {{ m }}{{ i === 0 ? " · 默认" : "" }}
          </option>
          <option value="">自定义模型 ID</option>
        </select>
      </label>
      <input
        v-if="custom"
        v-model.trim="p.cloud_model"
        placeholder="输入该厂商的聊天模型 ID"
        maxlength="180"
      />
      <p class="notice">
        发送时，角色设定、最终摘要、相关记忆（含匹配的历史原话）与对话会交给{{
          vendor?.name
        }}处理，可能产生费用。已配对的设备也能调用。
      </p>
    </template>

    <div class="recommend" :class="{ on: p.adaptive_length }">
      <label class="check">
        <input type="checkbox" v-model="p.adaptive_length" />
        按场景调整回复长度
      </label>
      <p class="hint">
        日常约 40～90 字，核对事实尽量一句说清，情感交流和剧情可稍长。优先遵循你指定的篇幅，实际长度由模型决定。
      </p>
    </div>
    <div class="row values">
      <label class="grow"
        >上下文窗口
        <input
          v-if="useRecommended"
          type="number"
          disabled
          :value="display('ctx')"
        />
        <select v-else v-model="p.ctx">
          <option v-for="n in [4096, 8192, 16384, 32768]" :value="n">
            {{ n }}
          </option>
        </select>
      </label>
      <label class="grow"
        >回复上限
        <input
          v-if="useRecommended"
          type="number"
          disabled
          :value="display('output')"
        />
        <input
          v-else
          type="number"
          min="64"
          :max="Math.min(4096, Math.floor(p.ctx / 3))"
          v-model.number="p.output"
        />
      </label>
    </div>
    <div class="row values" v-if="p.provider !== 'kimi'">
      <label
        class="grow"
        v-for="item in (['temperature', 'top_p', 'top_k'] as const).filter(
          (k) => !online || k !== 'top_k',
        )"
        >{{ { temperature: "温度", top_p: "Top P", top_k: "Top K" }[item] }}
        <input
          v-if="useRecommended"
          disabled
          type="number"
          :value="display(item)"
        />
        <input
          v-else
          type="number"
          :step="item === 'top_k' ? 1 : 0.01"
          v-model.number="p[item]"
        />
      </label>
    </div>
    <label class="check" v-if="!online"
      ><input
        v-if="useRecommended"
        type="checkbox"
        :checked="rec?.think"
        disabled
      /><input
        v-else
        type="checkbox"
        v-model="p.think"
      />开启思考（模型支持时）</label
    >
    <label
      >本地摘要模型
      <select aria-label="本地摘要模型" v-model="p.summary_model">
        <option value="">跟随本地模型 · {{ p.model }}</option>
        <option
          v-if="p.summary_model && !models.includes(p.summary_model)"
          :value="p.summary_model"
          disabled
        >
          {{ p.summary_model }} · 不可用
        </option>
        <option v-for="name in models" :key="name" :value="name">
          {{ name }}
        </option>
      </select>
    </label>
    <p class="hint">
      每次压缩由 Ollama 分两段总结，再合并精简。在线聊天也使用本地摘要模型。
    </p>
    <p v-if="!models.includes(p.summary_model || p.model)" class="problem">
      摘要模型当前不可用。压缩前请启动 Ollama 并选择已安装的本地模型。
    </p>
    <details>
      <summary>预设名称与写作提示词</summary>
      <label>预设名称<input v-model="p.name" /></label>
      <label
        >自定义写作提示词<textarea v-model="p.style" rows="4"></textarea>
      </label>
    </details>
    <p class="hint">
      保存会更新共用此预设的会话，并将它设为新会话默认值。本机配置对所有启用推荐的预设生效。
    </p>
    <div class="actions">
      <button class="primary" :disabled="!valid" @click="submit">
        保存并使用
      </button>
    </div>
  </div>
</template>
<style scoped>
.switcher {
  display: grid;
  grid-template-columns: 1fr 1fr;
  padding: 4px;
  background: #13151e;
  border: 1px solid var(--line);
  border-radius: 12px;
}
.switcher [aria-pressed="true"] {
  background: #353049;
  color: #ded6ff;
}
.model-settings {
  gap: 13px;
}
.reload {
  height: 40px;
  align-self: end;
}
.recommend {
  border: 1px solid var(--line);
  border-radius: 12px;
  background: #ffffff03;
  display: grid;
  gap: 7px;
  padding: 13px 15px;
  overflow-wrap: anywhere;
}
.recommend.on {
  border-color: #b69eff55;
  background: #b69eff09;
}
.recommend .check {
  font-size: 14px;
  font-weight: 600;
  gap: 8px;
}
.recommend .check svg,
.recommend small {
  color: var(--lilac);
}
.recommend p {
  font-size: 13px;
  line-height: 1.6;
}
.status {
  display: flex;
  align-items: center;
  gap: 3px;
  font-size: 12px;
  color: #72d4b2;
}
.status svg {
  width: 14px;
}
.recommend .hint,
.notice {
  font-size: 12px;
}
.notice {
  color: #efc28b;
}
.values input:disabled {
  color: #d4c7ff;
  background: #b69eff0d;
  opacity: 1;
}
.actions {
  bottom: 0;
  margin-bottom: -10px;
  box-shadow: 0 12px 0 var(--sheet);
  z-index: 1;
}
.actions button {
  width: 100%;
}
details label {
  margin-top: 12px;
}
</style>
