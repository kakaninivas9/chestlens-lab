import { useEffect, useState } from "react";
import { api } from "../api";

interface Props {
  submissionId: string;
  token: string;
  alt: string;
  className?: string;
  style?: React.CSSProperties;
}

export function AuthenticatedImage({ submissionId, token, alt, className, style }: Props) {
  const [src, setSrc] = useState<string | null>(null);
  const [error, setError] = useState(false);

  useEffect(() => {
    let active = true;
    let objectUrl: string | null = null;
    const controller = new AbortController();

    setError(false);
    api
      .fetchImageBlobUrl(token, submissionId, controller.signal)
      .then((url) => {
        if (!active) {
          URL.revokeObjectURL(url);
          return;
        }
        objectUrl = url;
        setSrc(url);
      })
      .catch(() => {
        if (active) setError(true);
      });

    return () => {
      active = false;
      controller.abort();
      if (objectUrl) URL.revokeObjectURL(objectUrl);
    };
  }, [submissionId, token]);

  if (error) {
    return (
      <div className={`flex items-center justify-center bg-navy-950 text-xs text-slate-400 ${className ?? ""}`}>
        Preview unavailable
      </div>
    );
  }

  if (!src) {
    return (
      <div className={`flex items-center justify-center bg-navy-950 text-xs text-slate-400 ${className ?? ""}`}>
        Loading…
      </div>
    );
  }

  return <img src={src} alt={alt} className={className} style={style} />;
}
