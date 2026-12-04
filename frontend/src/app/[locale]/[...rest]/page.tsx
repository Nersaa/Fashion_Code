import { notFound } from "next/navigation";

// Unknown addresses inside a language folder get the translated "not found" page
export default function CatchAll() {
  notFound();
}
