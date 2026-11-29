import type { Config } from "tailwindcss";

export default {
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        navy: {
          950: "#0a1d28",
          900: "#102e3d",
          800: "#173d50",
          700: "#204c59",
        },
        teal: {
          50: "#eef7f7",
          100: "#d4eceb",
          500: "#0d9488",
          600: "#087f83",
          700: "#066669",
        },
      },
    },
  },
  plugins: [],
} satisfies Config;
