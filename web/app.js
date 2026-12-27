// Rounds halves the way the engine does, so the numbers match its sentences.
const pounds = new Intl.NumberFormat("en-GB", {
  style: "currency", currency: "GBP", maximumFractionDigits: 0, signDisplay: "negative", roundingMode: "halfEven",
});
const count = new Intl.NumberFormat("en-GB", { maximumFractionDigits: 0 });

async function fetchJson(url) {
  const response = await fetch(url);
  if (!response.ok) throw new Error(`HTTP ${response.status}`);
  return response.json();
}

Vue.createApp({
  data: () => ({
    families: [],
    form: { family: "", budget: 9000, max_miles: 60000, miles_per_year: "" },
    loading: false,
    error: null,
    result: null,
    // The texts come from config/layer6.toml. Change both together.
    tones: {
      "Strong candidate": "good",
      "Fair deal": "good",
      "Good car, pricey": "neutral",
      "Not enough data": "neutral",
      "Check carefully": "caution",
      "Risky at this price": "caution",
      "Skip": "strong-caution",
    },
  }),

  async mounted() {
    try {
      this.families = await fetchJson("/api/families");
      this.form.family = this.families[0];
    } catch {
      this.error = "The list of models could not be loaded. Reload the page to try again.";
    }
  },

  methods: {
    money: (value) => pounds.format(value),
    whole: (value) => count.format(value),
    readable: (family) => family[0] + family.slice(1).toLowerCase(),

    async search() {
      this.loading = true;
      this.error = null;
      this.result = null;
      const query = new URLSearchParams(this.form);
      if (this.form.miles_per_year === "") query.delete("miles_per_year");
      try {
        this.result = await fetchJson(`/api/search?${query}`);
      } catch (error) {
        // fetch throws a TypeError only when the request did not reach the server.
        this.error = error instanceof TypeError
          ? "The search did not work. Check your connection and search again."
          : "The search did not work. Please try again.";
      } finally {
        this.loading = false;
      }
    },

    // Places the range of similar cars and the asking price on one line, with some room at both ends.
    scale({ asking, p25, p75 }) {
      const low = Math.min(asking, p25);
      const width = (Math.max(asking, p75) - low) * 1.3 || 1;
      const percent = (price) => `${((price - low) / width) * 100 + 11.5}%`;
      return {
        range: { left: percent(p25), width: `${((p75 - p25) / width) * 100}%` },
        marker: { left: percent(asking) },
      };
    },
  },
}).mount("#app");
