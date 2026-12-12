window.BlockDeck = {
  props: {
    form: { type: Object, required: true },
    preview: { type: Object, default: null },
    busy: { type: Boolean, default: false },
    heading: { type: String, default: "分组预览" },
    showPush: { type: Boolean, default: true },
    showDecode: { type: Boolean, default: true },
    showBlocks: { type: Boolean, default: true },
  },
  emits: ["decode", "push"],
  computed: {
    blocks() {
      return (this.preview && this.preview.blocks) || [];
    },
    afText() {
      const rows = (this.preview && this.preview.af) || [];
      if (!rows.length) return "这组没有交替频率";
      return rows.map((item) => item.label).join("  ");
    },
    verdictClass() {
      if (!this.preview) return "idle";
      return this.preview.airable ? "go" : "stop";
    },
    verdictTitle() {
      if (!this.preview) return "裁决针待命：先预览核对四块校验，或直接推进由机房裁决";
      if (this.preview.airable) return "可播针亮绿：四块校验全过，判据无红灯，准予写入正式播出册";
      const crc = (this.preview.reasons || []).find((r) => r.code === "CRC_FAIL");
      if (crc) return "禁播针亮红：块校验失配（CRC_FAIL）——坏组禁入正式播出册，精准剥入废组匣";
      const first = (this.preview.reasons || [])[0];
      return "禁播针亮红：" + (first ? first.text : "判据未过") + "——不得入正式播出册";
    },
    crcRedCount() {
      return this.blocks.filter((b) => !b.ok).length;
    },
  },
  methods: {
    bitHint(block) {
      if (!block || block.ok) return "校验对齐";
      if (block.clash) return "偏移落到另一组型";
      if (block.error_bit === null || block.error_bit === undefined) return "校验对不上";
      return "高位起第 " + (block.error_bit + 1) + " 位";
    },
  },
  template: `
    <section class="deck">
      <header class="deck-head">
        <p class="eyebrow">RDS · 组块作曲</p>
        <h2>{{ heading }}</h2>
      </header>
      <div class="verdict" :class="verdictClass" role="status" aria-live="polite" data-testid="draft-verdict">
        <span class="lamp"><i></i></span>
        <div class="verdict-text">
          <strong>{{ preview ? (preview.airable ? '可播针 · 绿' : '禁播针 · 红') : '裁决针 · 待裁' }}</strong>
          <span>{{ verdictTitle }}</span>
        </div>
        <em class="verdict-crc" v-if="preview && crcRedCount">校验红块 {{ crcRedCount }}/4</em>
      </div>
      <div class="composer">
        <label>带号</label>
        <input v-model="form.reel_no" maxlength="40" />
        <label>分组十六进制</label>
        <textarea v-model="form.hex_body" spellcheck="false" placeholder="四块信息字，或带校验字的 28 位"></textarea>
        <label>备注</label>
        <input v-model="form.note" maxlength="200" />
        <div class="row">
          <button v-if="showDecode" class="ghost" type="button" :disabled="busy" @click="$emit('decode')">先预览</button>
          <button v-if="showPush" class="primary" type="button" :disabled="busy" @click="$emit('push')">送入播出</button>
        </div>
      </div>
      <div class="summary" v-if="preview">
        <div>
          <b>{{ preview.group_code || '未解出' }}</b>
          <span v-if="preview.pi_hex"> · {{ preview.pi_hex }} {{ preview.call_name }}</span>
          <span v-if="preview.pty_name"> · {{ preview.pty_name }}</span>
        </div>
        <div class="sub">
          {{ preview.crc_label || '还没有校验' }}
          <span v-if="preview.ps_pair"> · 节目名段 {{ preview.ps_pair }}</span>
          <span v-if="preview.clock && preview.clock.iso"> · {{ preview.clock.iso }}</span>
          <span v-if="preview.radiotext && preview.radiotext.text"> · 文本 {{ preview.radiotext.text }}</span>
        </div>
        <div class="sub">{{ afText }}</div>
        <ul class="reasons" v-if="preview.reasons && preview.reasons.length">
          <li v-for="(reason, index) in preview.reasons" :key="index">{{ reason.text }}</li>
        </ul>
      </div>
      <div class="blocks" v-if="showBlocks">
        <article v-for="block in blocks" :key="block.name" class="block" :class="block.ok ? 'ok' : 'bad'">
          <div class="name">块 {{ block.name }}</div>
          <div class="hex">{{ block.info_hex }}</div>
          <div class="tiny">校验 {{ block.check_hex }}</div>
          <div class="tiny">综合征 {{ block.syndrome_hex }} / 预期 {{ block.expected_hex }}</div>
          <div class="tiny">{{ bitHint(block) }}</div>
        </article>
      </div>
    </section>
  `,
};
