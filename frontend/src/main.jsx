import { createRoot } from "react-dom/client";
import { Layers, RefreshCw, LogOut } from "lucide-react";
import { routes, useRoute } from "./routes/navigation";
import { useGateway } from "./hooks/useGateway";
import Login from "./pages/Login";
import Editor from "./components/Editor";
import "./app.css";

function App() {
  const gateway = useGateway();
  const route = useRoute();
  const Page = route.page;
  const brand = (
    <strong className="brand">
      <Layers />
      AI Gateway
    </strong>
  );
  if (!gateway.data) return <Login {...gateway} brand={brand} />;
  return (
    <div className="layout">
      <nav>
        {brand}
        <div className="caption">Workspace</div>
        {routes.map(({ id, title, icon: Icon }) => (
          <a
            key={id}
            href={"#/" + id}
            aria-current={route.id === id ? "page" : undefined}
          >
            <Icon />
            {title}
          </a>
        ))}
        <button onClick={() => location.reload()}>
          <LogOut />
          Sign out
        </button>
      </nav>
      <div className="workspace">
        <header>
          <span>
            Admin console　/　<b>{route.title}</b>
          </span>
          <button
            className="light"
            disabled={gateway.busy}
            onClick={() => gateway.run()}
          >
            <RefreshCw />
            Refresh
          </button>
        </header>
        <main>
          {gateway.error && !gateway.modal && (
            <p role="alert">{gateway.error}</p>
          )}
          <Page {...gateway} route={route} />
          <footer>
            Developer base URL　<code>{location.origin}/v1</code>
          </footer>
        </main>
      </div>
      {gateway.modal && <Editor key={gateway.modal.type} {...gateway} />}
    </div>
  );
}
createRoot(document.getElementById("root")).render(<App />);
