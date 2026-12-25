// Small pieces used on every page.
const PATHS = {
  home: "M4 11.5 12 4.5l8 7M6.5 9.5V19h11V9.5M10 19v-5h4v5", talk: "M5 6h14v10h-7l-4 3.5V16H5z", connect: "M9 4v5M15 4v5M6.5 9h11v3a5.5 5.5 0 0 1-11 0zM12 17.5V21",
  memory: "M6 4.5h9l3 3V19.5H6zM9 9.5h6M9 13h6M9 16.5h3.5", safety: "M12 3.8 19 6.5v5c0 4.3-2.8 7.2-7 8.8-4.2-1.6-7-4.5-7-8.8v-5zM9 12l2.2 2.2L15.2 10",
  settings: "M4 7h9M17 7h3M4 12h3M11 12h9M4 17h11M19 17h1M15 5v4M9 10v4M17 15v4", lock: "M6 11h12v8.5H6zM8.5 11V8a3.5 3.5 0 0 1 7 0v3", send: "M5 12h13M12.5 6.5 18 12l-5.5 5.5",
  close: "M6 6l12 12M18 6 6 18", mail: "M4 6.5h16v11H4zM4 7l8 6 8-6", check: "M5 12.5l4.5 4.5L19 7.5", plus: "M12 5v14M5 12h14", user: "M12 12a3.8 3.8 0 1 0 0-7.6 3.8 3.8 0 0 0 0 7.6M5 20c.6-3.8 3.4-5.6 7-5.6s6.400 1.800 7 5.600",
};
export const Icon = ({ name }) => <svg className="icon" viewBox="0 0 24 24" aria-hidden="true"><path d={PATHS[name]} /></svg>;

// The ring is the assistant itself. Its light says what it is doing.
export const Ring = ({ state = "idle" }) => <span className={`ring ${state}`} aria-hidden="true"><i /><i /><b><s /><s /><s /></b></span>;

export const Row = ({ children }) => <div className="row">{children}</div>;
