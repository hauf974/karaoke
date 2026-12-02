import { Link, Route, Routes } from "react-router-dom";
import { JoinPage } from "./routes/JoinPage";
import { ScreenPage } from "./routes/ScreenPage";
import { SpacePage } from "./routes/SpacePage";

export function App() {
  return (
    <Routes>
      <Route path="/" element={<Home />} />
      <Route path="/admin" element={<SpacePage space="admin" title="Administration" />} />
      <Route path="/remote" element={<SpacePage space="remote" title="Télécommande" />} />
      <Route path="/screen" element={<ScreenPage />} />
      <Route path="/join" element={<JoinPage />} />
      <Route path="*" element={<Home />} />
    </Routes>
  );
}

function Home() {
  return (
    <div className="card home">
      <h1>Karaoké LTN</h1>
      <p>Choisir un espace :</p>
      <p>
        <Link to="/admin">/admin</Link>
        <Link to="/remote">/remote</Link>
        <Link to="/screen">/screen</Link>
      </p>
    </div>
  );
}
