import type { Config } from "tailwindcss";

const config: Config = {
  content: ["./src/**/*.{js,ts,jsx,tsx,mdx}"],
  theme: {
    extend: {
      colors: {
        canvas: "#faf8f5",
        surface: "#ffffff",
        ink: "#1c1917",
        muted: "#57534e",
        line: "#e7e2d9",
        saffron: {
          DEFAULT: "#d97706",
          dark: "#b45309",
          soft: "#fef3c7",
        },
        brand: {
          50: "#fffbeb",
          100: "#fef3c7",
          200: "#fde68a",
          500: "#f59e0b",
          600: "#d97706",
          700: "#b45309",
        },
        leaf: {
          600: "#15803d",
          700: "#166534",
        },
      },
      fontFamily: {
        display: ["Fraunces", "Georgia", "Cambria", "Times New Roman", "serif"],
        sans: [
          "Plus Jakarta Sans",
          "Inter",
          "ui-sans-serif",
          "system-ui",
          "-apple-system",
          "Segoe UI",
          "sans-serif",
        ],
        mono: ["IBM Plex Mono", "ui-monospace", "SFMono-Regular", "Consolas", "monospace"],
      },
    },
  },
  plugins: [],
};

export default config;
