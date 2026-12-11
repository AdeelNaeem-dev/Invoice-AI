import { ScannerIcon } from "@solar-icons/react/linear/scanner";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Input } from "@/components/ui/input";

export default async function LoginPage({ searchParams }: { searchParams: Promise<{ error?: string }> }) {
  const { error } = await searchParams;
  return (
    // Covers the sidebar: there is nothing to navigate to before signing in.
    <div className="fixed inset-0 z-50 flex items-center justify-center overflow-auto bg-slate-950 p-4">
      <Card className="w-full max-w-sm p-8">
        <div className="mb-6 flex items-center justify-center gap-3">
          <span className="flex size-10 items-center justify-center rounded-lg bg-teal-600 text-white">
            <ScannerIcon className="size-5" aria-hidden />
          </span>
          <h1 className="text-xl font-semibold">InvoiceFlow AI</h1>
        </div>
        <form method="post" action="/auth" className="space-y-4 text-sm">
          <label className="block font-medium">
            Username
            <Input name="user" autoComplete="username" required className="mt-1 w-full" />
          </label>
          <label className="block font-medium">
            Password
            <Input name="password" type="password" autoComplete="current-password" required className="mt-1 w-full" />
          </label>
          {error && (
            <p role="alert" className="text-red-700">
              Wrong username or password.
            </p>
          )}
          <Button type="submit" className="w-full justify-center">
            Sign in
          </Button>
        </form>
      </Card>
    </div>
  );
}
