import { Navigate, Route, Routes } from "react-router-dom";
import { Gate } from "./components/Gate";
import { AppShell } from "./components/AppShell";
import { Admin } from "./screens/Admin";
import { AssistantScreen } from "./screens/AssistantScreen";
import { Closing } from "./screens/Closing";
import { Credit } from "./screens/Credit";
import { Dues } from "./screens/Dues";
import { Expiry } from "./screens/Expiry";
import { Home } from "./screens/Home";
import { Orders } from "./screens/Orders";
import { Report } from "./screens/Report";
import { Stock } from "./screens/Stock";
import { Tasks } from "./screens/Tasks";

export function App() {
  return (
    <Routes>
      <Route element={<AppShell />}>
        <Route index element={<Home />} />
        <Route path="expiry" element={<Gate min="cashier" feature="expiry"><Expiry /></Gate>} />
        <Route path="orders" element={<Gate min="pharmacist" feature="orders"><Orders /></Gate>} />
        <Route path="stock" element={<Stock />} />
        <Route path="report" element={<Gate min="pharmacist" feature="reports"><Report /></Gate>} />
        <Route path="closing" element={<Gate min="cashier" feature="closing"><Closing /></Gate>} />
        <Route path="credit" element={<Gate min="pharmacist" feature="credit"><Credit /></Gate>} />
        <Route path="dues" element={<Gate min="pharmacist" feature="dues"><Dues /></Gate>} />
        <Route path="tasks" element={<Gate min="pharmacist" feature="tasks"><Tasks /></Gate>} />
        <Route path="admin" element={<Gate min="owner"><Admin /></Gate>} />
        <Route path="assistant" element={<AssistantScreen />} />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Route>
    </Routes>
  );
}
