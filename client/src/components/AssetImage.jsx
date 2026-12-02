import { cn } from "@/lib/utils";
import { useAssetUrl } from "@/hooks/useAssetUrl";

export function AssetImage({ assetId, alt, className, ...props }) {
  const url = useAssetUrl(assetId);
  if (!url) {
    return <div className={cn("bg-elevated", className)} aria-label={alt} />;
  }
  return <img src={url} alt={alt} className={cn("h-full w-full object-cover", className)} {...props} />;
}
