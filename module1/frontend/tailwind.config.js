/** @type {import('tailwindcss').Config} */
export default {
  darkMode: "class",
  content: ["./index.html", "./src/**/*.{js,jsx}"],
  theme: { extend: { colors: {
    brand: { 50: "#eef4fb", 100: "#d8e5f5", 500: "#2b6cc4", 600: "#1b4f9c", 700: "#123b78" },
    nse: { navy: "#0a2a5e", deep: "#071d44", orange: "#f26522", up: "#0a9f5a", down: "#d8352a" },
  } } },
  plugins: [],
};
