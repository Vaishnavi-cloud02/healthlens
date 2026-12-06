import { Link } from "react-router-dom";

export default function TextLink({ to, children }) {
  return (
    <Link
      to={to}
      className="text-[15px] text-sage-deep underline decoration-transparent underline-offset-[3px] hover:decoration-current"
    >
      {children}
    </Link>
  );
}
