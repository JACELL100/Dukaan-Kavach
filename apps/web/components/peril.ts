import { CloudRain, Thermometer, Ban, Zap, Waves, CircleDot } from "lucide-react";
import type { Peril } from "@/lib/types";
export const perilIcon: Record<Peril, typeof CloudRain> = { rain: CloudRain, heat: Thermometer, bandh: Ban, power: Zap, flood: Waves, other: CircleDot };
