import defaultTheme from "tailwindcss/defaultTheme";
import type { Config } from "tailwindcss";

const config: Config = {
  content: ["./src/**/*.{js,ts,jsx,tsx,mdx}"],
  theme: {
    extend: {
      colors: {
        ink: "#101828",
        mist: "#f5f7fa",
        steel: "#667085",
        signal: "#175cd3",
        surface: "#ffffff",
        border: "#e4e7ec",
        sidebar: "#111827",
        "sidebar-secondary": "#1f2937",
        primary: "#175cd3",
        "primary-hover": "#1849a9",
        success: "#079455",
        warning: "#dc6803",
        critical: "#d92d20",
        info: "#1570ef",
        neutral: "#667085",
      },
      fontFamily: {
        sans: ["var(--font-inter)", ...defaultTheme.fontFamily.sans],
      },
      boxShadow: {
        panel: "0 1px 2px rgba(16, 24, 40, 0.06)",
        modal: "0 20px 32px rgba(16, 24, 40, 0.12)",
      },
      borderRadius: {
        xl: "12px",
        "2xl": "12px",
      },
    },
  },
  plugins: [],
};

export default config;
