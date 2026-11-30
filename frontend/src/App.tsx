import { Link, Route, Routes } from "react-router-dom";
import { SpacePage } from "./routes/SpacePage";

export function App() {
  return (
    <Routes>
      <Route path="/" element={<Home />} />
      <Route path="/admin" element={<SpacePage space="admin" title="Administration" />} />
      <Route path="/remote" element={<SpacePage space="remote" title="Télécommande" />} />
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
      </p>
    </div>
  );
}
