export type Entry = {
  name: string;
  keys: string[];
  priority: number;
  enabled: boolean;
  constant: boolean;
  content: string;
};
export type Card = {
  id?: string;
  rev?: number;
  name: string;
  description: string;
  personality: string;
  scenario: string;
  first_mes: string;
  alternate_greetings: string[];
  mes_example: string;
  image: string;
  book: Entry[];
};
export type Parameters = {
  ctx: number;
  output: number;
  temperature: number;
  top_p: number;
  top_k: number;
  think: boolean;
};
export type Recommendation = Parameters & {
  note: string;
  sample?: {
    ctx: number;
    gpu_percent: number;
    tokens_per_second: number;
    reply_tokens: number;
  };
};
export type ModelSettings = {
  default: string;
  error: string;
  local: boolean;
  profiles: Record<
    string,
    {
      name: string;
      gpu: string;
      vram_gb: number;
      ram_gb: number;
      models: Record<string, Recommendation>;
    }
  >;
  providers: Record<
    string,
    { name: string; base: string; models: string[]; configured: boolean }
  >;
};
export type Preset = Parameters & {
  provider: string;
  last_provider: string;
  cloud_model: string;
  summary_model: string;
  recommended: boolean;
  adaptive_length: boolean;
  name: string;
  model: string;
  style: string;
};
export type Checkpoint = {
  model?: string;
  segments?: {
    start: number;
    end: number;
    summary: string;
    pending?: string[];
  }[];
  end: number;
  at: number;
  state: string;
  summary: string;
  facts: string[];
};
type Line = {
  speaker_id?: string;
  target_ids?: string[];
  role: string;
  text: string;
  at: number;
  selected: number;
  versions: string[];
};
type Session = { id: string; title: string; rev: number; busy: boolean };
export type Story = Session & {
  cast?: (Card & { id: string })[];
  scenario?: string;
  directed?: boolean;
  laya?: boolean;
  scene_state?: {
    time: string;
    location: string;
    characters: Record<string, string>;
  };
  effective: Preset;
  pinned: string[];
  card: Card;
  user: string;
  persona: string;
  messages: Line[];
  preset: number;
  checkpoints: Checkpoint[];
  preview: {
    messages: unknown[];
    parts: Record<string, number>;
    used: number;
    archived: number;
    omitted: number;
  };
  stats: {
    laya?: {
      ms: number;
      selected: boolean;
      quick: boolean;
      failed: boolean;
    } | null;
    input: number;
    output: number;
    model: string;
    reason: string;
  };
  last_prompt: unknown[];
};
export type Index = {
  group_enabled?: boolean;
  laya_available?: boolean;
  stories: (Session & { updated: number; name: string; image: string })[];
  config: {
    hardware: string;
    presets: Preset[];
    active: number;
    book: Entry[];
    rev: number;
  };
  cards: Card[];
  lan: string;
  pin: string;
};
export const clone = <T>(x: T): T => JSON.parse(JSON.stringify(x));
export const image = (name: string) =>
  name ? "/api/image/" + name : "/feather.svg";
export async function request(
  path: string,
  data?: unknown,
  method?: string,
  signal?: AbortSignal,
) {
  const upload = data instanceof FormData;
  const res = await fetch("/api/" + path, {
    signal,
    method: method || (data ? "POST" : "GET"),
    headers: upload
      ? { "x-virchat": "1" }
      : { "content-type": "application/json", "x-virchat": "1" },
    body: upload ? data : JSON.stringify(data),
  });
  if (!res.ok) {
    if (res.status === 401) window.dispatchEvent(new Event("pair"));
    const detail = (await res.json().catch(() => ({}))).detail;
    throw new Error(
      typeof detail === "string"
        ? detail
        : "操作失败，请检查输入内容或刷新页面",
    );
  }
  return res;
}
export async function api<T = any>(
  path: string,
  data?: unknown,
  method?: string,
): Promise<T> {
  return (await request(path, data, method)).json();
}
export async function upload(event: Event, kind: string) {
  const input = event.target as HTMLInputElement;
  if (!input.files?.length) return;
  const form = new FormData();
  form.set("file", input.files[0]);
  input.value = "";
  return api("import/" + kind, form);
}
