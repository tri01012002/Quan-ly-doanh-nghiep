"use client";

import React from "react";
import { dispatchBookingOpen, trackEvent } from "@/lib/analytics";

interface BookingTriggerButtonProps
  extends React.ButtonHTMLAttributes<HTMLButtonElement> {
  serviceId?: number;
  optionId?: number;
  serviceName?: string;
  durationMinutes?: number;
}

export function BookingTriggerButton({
  className,
  children,
  serviceId,
  optionId,
  serviceName,
  durationMinutes,
  type = "button",
  onClick,
  ...rest
}: BookingTriggerButtonProps) {
  const handleClick = (event: React.MouseEvent<HTMLButtonElement>) => {
    onClick?.(event);
    if (event.defaultPrevented) return;

    trackEvent("booking_cta_click", {
      service_id: serviceId,
      service_name: serviceName,
      service_duration_minutes: durationMinutes,
      service_option_id: optionId,
    });

    dispatchBookingOpen({
      serviceId: Number.isInteger(serviceId) && (serviceId ?? 0) > 0 ? serviceId : undefined,
      optionId: Number.isInteger(optionId) && (optionId ?? 0) > 0 ? optionId : undefined,
    });
  };

  return (
    <button type={type} className={className} onClick={handleClick} {...rest}>
      {children}
    </button>
  );
}
