"use client";
import { useEffect } from "react";
import { motion, useSpring, useTransform } from "motion/react";

/** Number that springs to its new value (counts up / down) instead of jumping. */
export function AnimatedNumber({ value, className, format }: { value: number; className?: string; format?: (n: number) => string }) {
  const spring = useSpring(value, { stiffness: 90, damping: 20, mass: 0.6 });
  const text = useTransform(spring, (v) => (format ? format(v) : Math.round(v).toLocaleString()));
  useEffect(() => {
    spring.set(value);
  }, [spring, value]);
  return <motion.span className={className}>{text}</motion.span>;
}
