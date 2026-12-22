import { useTheme } from "@/components/theme/theme-provider";
import Logo from "/logo.png";
import LogoLight from "/logo-light.png";

export default function AppLogo() {
  const { theme } = useTheme();
  return <img src={theme === "dark" ? Logo : LogoLight} alt="Zohelo-data" className="h-6" />;
}
