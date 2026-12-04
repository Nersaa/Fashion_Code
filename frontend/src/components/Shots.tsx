import Image from "next/image";

import type { Screenshot } from "@/lib/types";

/** A horizontal strip of screenshots: posts from the closed group or reviews. */
export function Shots({ shots, alt }: { shots: Screenshot[]; alt: string }) {
  return (
    <div className="shots">
      {shots.map((shot) =>
        shot.image ? (
          <figure className="shot" key={shot.id}>
            <Image src={shot.image} alt={alt} width={520} height={1126} sizes="260px" />
            {shot.caption ? <figcaption>{shot.caption}</figcaption> : null}
          </figure>
        ) : null,
      )}
    </div>
  );
}
