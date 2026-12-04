import { Link } from "@/i18n/navigation";
import { brandLines } from "@/lib/format";

export function Brand({ name }: { name: string }) {
  return (
    <Link className="brand" href="/">
      {brandLines(name).map((line) => (
        <span key={line}>{line}</span>
      ))}
    </Link>
  );
}
