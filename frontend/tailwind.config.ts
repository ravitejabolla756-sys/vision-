import type { Config } from "tailwindcss";

const config: Config = {
  content: ["./src/**/*.{js,ts,jsx,tsx,mdx}"],
  theme: {
    extend: {
      colors: {
        ink: "#111827",
        mist: "#edf2f7",
        steel: "#475569",
        signal: "#b45309",
      },
    },
  },
  plugins: [],
};

export default config;
