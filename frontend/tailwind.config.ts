import type { Config } from "tailwindcss";

const config: Config = {
  darkMode: "class",
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      fontFamily: {
        sans: ["Inter", "system-ui", "-apple-system", "sans-serif"],
      },
      colors: {
        brand: {
          navy: "#0F172A",
          teal: "#0D9488",
          blue: "#2563EB",
          light: "#F8FAFC",
          dark: "#020617",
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
