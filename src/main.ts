import { createApp } from "vue";
import App from "./App.vue";
import "./style.css";
import { notify } from "./state";
const a = createApp(App);
a.config.errorHandler = (err: any) =>
  notify(err.message || "操作没完成，请再试一次");
a.mount("#app");
