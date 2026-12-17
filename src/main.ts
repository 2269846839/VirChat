import { createApp } from "vue";
import App from "./App.vue";
import "./style.css";
const app = createApp(App);
app.config.errorHandler = (err) =>
  window.dispatchEvent(new CustomEvent("app-error", { detail: err }));
app.mount("#app");
