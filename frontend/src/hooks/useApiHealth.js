import { useEffect, useState } from "react";
import { fetchServiceHealth } from "../services/api";

export function useApiHealth() {
  const [health, setHealth] = useState({ status: "loading", data: null });

  useEffect(() => {
    let ignore = false;

    fetchServiceHealth()
      .then((data) => {
        if (!ignore) setHealth({ status: "ready", data });
      })
      .catch(() => {
        if (!ignore) setHealth({ status: "unreachable", data: null });
      });

    return () => {
      ignore = true;
    };
  }, []);

  return health;
}
