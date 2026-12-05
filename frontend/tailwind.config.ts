import type { Config } from "tailwindcss";

const config: Config = {
  darkMode: "class",
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      fontFamily: {
        sans: ["Plus Jakarta Sans", "Inter", "system-ui", "-apple-system", "sans-serif"],
        mono: ["JetBrains Mono", "ui-monospace", "SFMono-Regular", "monospace"],
      },
      colors: {
        brand: {
          navy: "#0F172A",
          teal: "#0D9488",
          blue: "#2563EB",
          light: "#F8FAFC",
          dark: "#090E1A",
          success: "#16A34A",
          warning: "#F59E0B",
          danger: "#DC2626",
          neutral: "#64748B",
        },
      },
    },
  },
  plugins: [],
};

export default config;
