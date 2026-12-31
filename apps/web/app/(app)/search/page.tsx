import { redirect } from "next/navigation";

export default function SearchRedirectPage() {
  redirect("/assistant?tab=search");
}
