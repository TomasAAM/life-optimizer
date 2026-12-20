import { defineConfig } from "vite";
import tailwindcss from "@tailwindcss/vite";

export default defineConfig({
  base: "./",
  plugins: [tailwindcss()],
  build: {
    rolldownOptions: {
      output: {
        codeSplitting: {
          groups: [
            { name: "charts", test: /echarts/, maxSize: 1100000 },
            { name: "drawing", test: /zrender/ },
            { name: "auth", test: /@supabase/ },
          ],
        },
      },
    },
  },
});
