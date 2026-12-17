<script setup lang="ts">
import { Plus, Trash2, FileUp, Download } from "lucide-vue-next";
import { upload, type Entry } from "./api";
const book = defineModel<Entry[]>({ required: true });
async function load(e: Event) {
  const entries = await upload(e, "book");
  if (entries) book.value.push(...entries);
}
function download() {
  const link = document.createElement("a");
  link.href = URL.createObjectURL(
    new Blob(
      [
        JSON.stringify({
          entries: book.value.map((e, i) => ({
            ...e,
            id: i,
            insertion_order: e.priority,
          })),
        }),
      ],
      { type: "application/json" },
    ),
  );
  link.download = "worldbook.json";
  link.click();
  setTimeout(() => URL.revokeObjectURL(link.href), 2000);
}
</script>
<template>
  <div class="row wrap">
    <button
      class="soft"
      @click="
        book.unshift({
          name: '',
          keys: [],
          priority: 100,
          enabled: true,
          constant: false,
          content: '',
        })
      "
    >
      <Plus />添加条目
    </button>
    <label class="soft"
      ><FileUp />导入<input hidden type="file" accept=".json" @change="load"
    /></label>
    <button @click="download"><Download />导出</button>
  </div>
  <p class="hint">
    最近 4
    条消息命中任意关键词时加入，常驻条目无需命中。优先级高的先加入，合计最多约
    600 tokens。
  </p>
  <article class="box" v-for="(e, i) in book" :key="i">
    <div class="row">
      <input v-model="e.name" placeholder="条目名称" /><label class="check"
        ><input type="checkbox" v-model="e.enabled" />启用</label
      ><label class="check"
        ><input type="checkbox" v-model="e.constant" />常驻</label
      ><button title="删除条目" @click="book.splice(i, 1)"><Trash2 /></button>
    </div>
    <div class="row">
      <label class="grow"
        >关键词<input
          :value="e.keys.join(',')"
          @input="
            e.keys = ($event.target as HTMLInputElement).value.split(/[,，]/)
          "
          placeholder="用逗号分隔" /></label
      ><label style="width: 80px"
        >优先级<input type="number" v-model.number="e.priority"
      /></label>
    </div>
    <textarea v-model="e.content" placeholder="世界书正文" rows="3"></textarea>
  </article>
</template>
