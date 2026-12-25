import { createRoot } from "react-dom/client";
import "@fontsource-variable/instrument-sans/index.css";
import "@fontsource/mukta/devanagari-400.css";
import "@fontsource/mukta/devanagari-600.css";
import "./style.css";
import App from "./App.jsx";

createRoot(document.getElementById("root")).render(<App />);
