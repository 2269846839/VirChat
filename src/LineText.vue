<script setup lang="ts">
import { computed } from "vue";
const p = defineProps<{ text: string }>();
const parts = computed(() =>
  p.text.split(/(\*[^*\n]+\*|【[^】]+】|“[^”]+”)/g).filter(Boolean),
);
</script>
<template>
  <div class="prose">
    <span
      v-for="(piece, i) in parts"
      :key="i"
      :class="{
        narration: piece.startsWith('*'),
        thought: piece.startsWith('【'),
        speech: piece.startsWith('“'),
      }"
      >{{
        piece.startsWith("*") && piece.endsWith("*")
          ? piece.slice(1, -1)
          : piece
      }}</span
    >
  </div>
</template>
