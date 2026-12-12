export default {
  name: "flowmind-webhook-gateway",
  main: "src/index.ts",
  compatibility_date: "2026-01-01",
  ai: {
    binding: "AI",
  },
  kv_namespaces: [
    {
      binding: "FLOWMIND_KV",
    },
  ],
};
