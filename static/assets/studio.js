const { createApp, ref, onMounted } = Vue;

createApp({
  components: { ReelLane, BlockDeck, MeterRail },
  setup() {
    const token = ref(localStorage.getItem("ribwave.token") || "");
    const user = ref(null);
    const badge = ref("rib01");
    const pin = ref("rib01");
    const err = ref("");
    const busy = ref(false);
    const reels = ref([]);
    const onAir = ref([]);
    const scrap = ref([]);
    const power = ref([]);
    const stats = ref({ route: "B_PRECISE_QUARANTINE", on_air_total: 0, scrap_total: 0, crc_fail_total: 0 });
    const preview = ref(null);
    const selectedId = ref(0);
    const form = ref({ reel_no: "RW-CRC-01", hex_body: "", note: "" });

    function authHeaders() {
      return {
        Authorization: "Bearer " + token.value,
        "Content-Type": "application/json",
      };
    }

    async function readJson(response) {
      const text = await response.text();
      let data = null;
      if (text) {
        try { data = JSON.parse(text); } catch (error) { data = null; }
      }
      if (!response.ok) {
        const detail = data && data.detail;
        const message = typeof detail === "string" ? detail : text || "请求没有完成";
        throw new Error(message);
      }
      return data;
    }

    async function api(path, options) {
      const response = await fetch(path, {
        ...(options || {}),
        headers: { ...authHeaders(), ...((options && options.headers) || {}) },
      });
      return readJson(response);
    }

    async function refresh() {
      if (!token.value) return;
      user.value = await api("/api/studio/me");
      reels.value = await api("/api/studio/reels");
      onAir.value = await api("/api/studio/on-air");
      scrap.value = await api("/api/studio/scrap");
      power.value = await api("/api/studio/power");
      try {
        stats.value = await api("/api/studio/stats");
      } catch (error) {
        // 旧后端没有 stats 时不拖垮主屏，计数回退到列表长度
        stats.value = {
          route: "B_PRECISE_QUARANTINE",
          reels_total: reels.value.length,
          on_air_total: onAir.value.length,
          scrap_total: scrap.value.length,
          crc_fail_total: scrap.value.filter((t) => t.reason_code === "CRC_FAIL").length,
        };
      }
    }

    async function doLogin() {
      err.value = "";
      busy.value = true;
      try {
        const data = await readJson(await fetch("/api/studio/login", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ badge: badge.value, pin: pin.value }),
        }));
        token.value = data.token;
        localStorage.setItem("ribwave.token", data.token);
        await refresh();
        if (reels.value.length) pick(reels.value[0]);
      } catch (error) {
        err.value = error.message || "登录没有完成";
      } finally {
        busy.value = false;
      }
    }

    function logout() {
      token.value = "";
      user.value = null;
      localStorage.removeItem("ribwave.token");
    }

    async function decodeHex(hexBody) {
      preview.value = await api("/api/studio/decode", {
        method: "POST",
        body: JSON.stringify({ hex_body: hexBody }),
      });
    }

    async function pick(row) {
      selectedId.value = row.id;
      form.value = {
        reel_no: row.reel_no,
        hex_body: row.hex_body,
        note: row.note || "",
      };
      try {
        await decodeHex(row.hex_body);
      } catch (error) {
        err.value = error.message || "解码没有完成";
      }
    }

    async function decode() {
      err.value = "";
      busy.value = true;
      try {
        await decodeHex(form.value.hex_body);
      } catch (error) {
        err.value = error.message || "解码没有完成";
      } finally {
        busy.value = false;
      }
    }

    async function push() {
      err.value = "";
      busy.value = true;
      try {
        const result = await api("/api/studio/push", {
          method: "POST",
          body: JSON.stringify(form.value),
        });
        preview.value = result.preview;
        await refresh();
        const found = reels.value.find((row) => row.reel_no === form.value.reel_no);
        if (found) selectedId.value = found.id;
      } catch (error) {
        err.value = error.message || "推进没有完成";
      } finally {
        busy.value = false;
      }
    }

    onMounted(async () => {
      if (!token.value) return;
      try {
        await refresh();
        if (reels.value.length) await pick(reels.value[0]);
      } catch (error) {
        logout();
      }
    });

    return {
      token, user, badge, pin, err, busy, reels, onAir, scrap, power, stats,
      preview, selectedId, form, doLogin, logout, pick, decode, push,
    };
  },
  template: `
    <div v-if="!user" class="gate" data-testid="login-page">
      <form class="gate-card" data-testid="login-form" @submit.prevent="doLogin">
        <p class="eyebrow">RIBWAVE · ribwave-01</p>
        <h1>江岸发射台</h1>
        <p class="lede">夜班值机单屏：登录条 · 组块作曲 · 带轴时间线 · 正式播出册 · 废组匣与发射功率针同屏核对。既定路线：CRC 坏组精准剥废、绝不入册。</p>
        <label>工号</label>
        <input v-model="badge" data-testid="badge-input" autocomplete="username" />
        <label>口令</label>
        <input v-model="pin" data-testid="pin-input" type="password" autocomplete="current-password" />
        <p class="err">{{ err }}</p>
        <button class="primary" data-testid="login-button" type="submit" :disabled="busy">进入机房</button>
        <p class="hint">值班工号 rib01 / 口令 rib01（备值 rib02 / rib02）</p>
      </form>
    </div>
    <div v-else class="desk desk-tri">
      <header class="topbar" data-testid="login-bar">
        <div class="brand">
          <strong>江岸发射台</strong>
          <span>{{ user.desk }} · {{ user.display_name }} · 登录条 {{ user.badge }} · 三栏同屏</span>
        </div>
        <div class="row">
          <span class="err">{{ err }}</span>
          <span class="who">工号 {{ user.badge }}</span>
          <button class="ghost" type="button" @click="logout">交班退出</button>
        </div>
      </header>
      <div class="route-banner" data-testid="route-banner">
        <span class="route-chip">既定路线 · 乙（精准剥废，不连坐）</span>
        <span class="route-rule">块校验失败禁入正式播出册：失配分组精准剥入废组匣并持久化计数；同批四块全过的合规分组照常入册。</span>
        <span class="route-counts">
          正式册 <b data-testid="banner-air">{{ stats.on_air_total }}</b>
          · 废组匣 <b data-testid="banner-scrap">{{ stats.scrap_total }}</b>
          · CRC 拒入 <b data-testid="banner-crc">{{ stats.crc_fail_total }}</b>
        </span>
      </div>
      <main class="stage tri">
        <reel-lane :reels="reels" :selected-id="selectedId" :total="stats.reels_total" @pick="pick"></reel-lane>
        <block-deck
          heading="组块作曲台"
          :form="form"
          :preview="preview"
          :busy="busy"
          :show-blocks="true"
          @decode="decode"
          @push="push"
        ></block-deck>
        <meter-rail :power="power" :on-air="onAir" :scrap="scrap" :stats="stats"></meter-rail>
      </main>
    </div>
  `,
}).mount("#app");
