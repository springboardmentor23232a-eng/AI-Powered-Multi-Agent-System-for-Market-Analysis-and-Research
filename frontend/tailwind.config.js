/** @type {import('tailwindcss').Config} */
export default {
  darkMode: "class",
  content: ["./index.html", "./src/**/*.{js,jsx}"],
  theme: {
    extend: {
      fontFamily: { sans: ["Inter", "system-ui", "sans-serif"] },
      colors: {
        navy: { 700: "#16233f", 800: "#0f1b33", 900: "#0a1426" },
        brand: { 50: "#eff6ff", 100: "#dbeafe", 500: "#2563eb", 600: "#1d4ed8" },
        teal: { 400: "#2dd4bf", 500: "#14b8a6", 600: "#0d9488" },
      },
    },
  },
  plugins: [],
};
