#include "LEDController.h"
LEDController::LEDController() : color(255, 255, 255), progress(0)
{
	stripe = new NeoPixelBus<NeoGrbFeature, Neo800KbpsMethod>(LED_STRIPE_PIXELS, PIN_NEOPIXEL);
}

void LEDController::begin()
{
	pinMode(PIN_NEOPIXEL, OUTPUT);
	stripe->Begin();
	setType(LEDType::LED_TYPE_OFF);
}

void LEDController::update(bool force)
{
	unsigned long temp_millis = millis();
	switch (type)
	{

	case LEDType::LED_TYPE_OFF:
	{
		if (force)
		{
			stripe->ClearTo({0, 0, 0});
			stripe->Show();
		}
	}
	break;

	case LEDType::LED_TYPE_CONTINOUS:
	{
		if (force)
		{
			stripe->ClearTo({0, 255, 0});
			stripe->Show();
		}
	}
	break;

	case LEDType::LED_TYPE_BLINK:
	{
		if (force || (temp_millis >= last_change + 1000))
		{
			// blink yellow, starting with the on phase
			if (frame == 0)
				stripe->ClearTo({255, 255, 0});
			else
				stripe->ClearTo({0, 0, 0});

			stripe->Show();
			frame = !frame;
			last_change = temp_millis;
		}
	}
	break;

	case LEDType::LED_TYPE_RAINBOW:
	{
		if (force || (temp_millis > frame_start_millis + 50))
		{
			if (!force)
				frame++;
			if (frame >= LED_STRIPE_PIXELS)
				frame = 0;
			frame_start_millis = temp_millis;
			for (int i = 0; i < LED_STRIPE_PIXELS; i++)
			{
				int pos = (i + frame) % LED_STRIPE_PIXELS;
				// divide by the pixel count, not count - 1: hue 1.0 is red again, the same as hue 0
				HsbColor color = {(float)pos / LED_STRIPE_PIXELS, 1.0, 0.8};
				stripe->SetPixelColor(i, color);
			}
			stripe->Show();
		}
	}
	break;

	case LEDType::LED_TYPE_POSITION_WATERFALL:
	{
		if (force || (temp_millis > frame_start_millis + 50))
		{
			int period = 10;
			if (!force)
				frame++;
			if (frame >= period)
				frame = 0;
			frame_start_millis = temp_millis;
			for (int i = 0; i < LED_STRIPE_PIXELS; i++)
			{
				int dist = (abs(i - platform_position) + frame) % period;
				if (dist > (period - 1) / 2)
					dist = period - dist;
				float brightness = max(1 - dist / 3.0, 0.0);
				RgbColor color = {0, 0, (byte)(255 * brightness * brightness)};
				stripe->SetPixelColor(i, color);
			}
			stripe->Show();
		}
	}
	break;

	case LEDType::LED_TYPE_DRAFT_POSITION:
	{
		if (force || (temp_millis > frame_start_millis + 80))
		{
			int period = 20;
			if (!force)
				frame++;
			if (frame >= period)
				frame = 0;
			frame_start_millis = temp_millis;
			for (int i = 0; i < LED_STRIPE_PIXELS; i++)
			{
				int dist = (abs(i - draft_position) + frame) % period;
				if (dist > (period - 1) / 2)
					dist = period - dist;
				float brightness = max(1 - dist / 3.0, 0.0);
				if (abs(i - draft_position) < 2)
					brightness = 1;
				RgbColor color = {0, (byte)(255 * brightness * brightness), 0};
				stripe->SetPixelColor(i, color);
			}
			stripe->Show();
		}
	}
	break;
	case LEDType::LED_TYPE_BREATHING:
	{
		// the whole strip fades in and out, while its colour drifts slowly
		if (force || (temp_millis > frame_start_millis + 20))
		{
			frame_start_millis = temp_millis;
			float phase = (float)(temp_millis % BREATHING_PERIOD_MS) / BREATHING_PERIOD_MS;
			float wave = 0.5 - 0.5 * cos(2 * PI * phase);
			float brightness = 0.05 + 0.6 * wave * wave;
			float hue = (float)(temp_millis % BREATHING_HUE_PERIOD_MS) / BREATHING_HUE_PERIOD_MS;
			stripe->ClearTo(HsbColor(hue, 0.8, brightness));
			stripe->Show();
		}
	}
	break;

	case LEDType::LED_TYPE_RAINBOW_SLOW:
	{
		// RAINBOW, but one round takes RAINBOW_SLOW_PERIOD_MS and it is dimmer
		if (force || (temp_millis > frame_start_millis + 30))
		{
			frame_start_millis = temp_millis;
			float offset = (float)(temp_millis % RAINBOW_SLOW_PERIOD_MS) / RAINBOW_SLOW_PERIOD_MS;
			for (int i = 0; i < LED_STRIPE_PIXELS; i++)
			{
				float hue = (float)i / LED_STRIPE_PIXELS + offset;
				if (hue >= 1)
					hue -= 1;
				stripe->SetPixelColor(i, HsbColor(hue, 1.0, 0.4));
			}
			stripe->Show();
		}
	}
	break;

	case LEDType::LED_TYPE_DRINK_READY:
	{
		// green waves run outward from the platform, which glows
		if (force || (temp_millis > frame_start_millis + 40))
		{
			int period = 12;
			if (!force)
				frame++;
			if (frame >= period)
				frame = 0;
			frame_start_millis = temp_millis;
			for (int i = 0; i < LED_STRIPE_PIXELS; i++)
			{
				int distance = abs(i - platform_position);
				// + period keeps it positive: % of a negative number is negative in C
				int dist = (distance - frame + period) % period;
				if (dist > period / 2)
					dist = period - dist;
				float brightness = max(1 - dist / 2.5, 0.0);
				if (distance < 2)
					brightness = 1;
				RgbColor color = {0, (byte)(255 * brightness * brightness), (byte)(60 * brightness * brightness)};
				stripe->SetPixelColor(i, color);
			}
			stripe->Show();
		}
	}
	break;

	case LEDType::LED_TYPE_TWINKLE:
	{
		// pixels light up at random in soft colours and fade out again
		if (force || (temp_millis > frame_start_millis + 30))
		{
			frame_start_millis = temp_millis;
			if (force)
				memset(twinkle_level, 0, sizeof(twinkle_level));
			for (int i = 0; i < LED_STRIPE_PIXELS; i++)
			{
				if (twinkle_level[i] > 0)
					twinkle_level[i] = twinkle_level[i] * 31 / 32;
				else if (random(TWINKLE_CHANCE) == 0)
				{
					twinkle_level[i] = 255;
					twinkle_hue[i] = random(256);
				}
				float brightness = twinkle_level[i] / 255.0;
				stripe->SetPixelColor(i, HsbColor(twinkle_hue[i] / 256.0, 0.5, 0.6 * brightness * brightness));
			}
			stripe->Show();
		}
	}
	break;

	case LEDType::LED_TYPE_COLOR_DRAFT:
	{
		// DRAFT_POSITION in the colour of SetLEDColor: waves run to the pump
		if (force || (temp_millis > frame_start_millis + 80))
		{
			int period = 20;
			if (!force)
				frame++;
			if (frame >= period)
				frame = 0;
			frame_start_millis = temp_millis;
			for (int i = 0; i < LED_STRIPE_PIXELS; i++)
			{
				int dist = (abs(i - draft_position) + frame) % period;
				if (dist > (period - 1) / 2)
					dist = period - dist;
				float brightness = max(1 - dist / 3.0, 0.0);
				if (abs(i - draft_position) < 2)
					brightness = 1;
				stripe->SetPixelColor(i, dimmed(brightness * brightness));
			}
			stripe->Show();
		}
	}
	break;

	case LEDType::LED_TYPE_PROGRESS:
	{
		// a bar from the first pump, filled up to the progress in the colour;
		// its last pixel pulses, the rest of the strip glows faintly
		if (force || (temp_millis > frame_start_millis + 20))
		{
			frame_start_millis = temp_millis;
			int filled = progress * LED_STRIPE_PIXELS / 100;
			float tip = 0.1 + 0.9 * pulse(temp_millis, PROGRESS_PULSE_PERIOD_MS);
			for (int i = 0; i < LED_STRIPE_PIXELS; i++)
			{
				if (i < filled)
					stripe->SetPixelColor(i, dimmed(0.6));
				else if (i == filled)
					stripe->SetPixelColor(i, dimmed(tip));
				else
					stripe->SetPixelColor(i, dimmed(0.03));
			}
			stripe->Show();
		}
	}
	break;

	case LEDType::LED_TYPE_COLOR_PULSE:
	{
		if (force || (temp_millis > frame_start_millis + 20))
		{
			frame_start_millis = temp_millis;
			showPulseAtTarget(color, RgbColor(0, 0, 0), temp_millis, COLOR_PULSE_PERIOD_MS);
		}
	}
	break;

	case LEDType::LED_TYPE_ERROR_PULSE:
	{
		// red where it went wrong (the platform's target, e.g. the empty pump),
		// the rest of the strip dim red
		if (force || (temp_millis > frame_start_millis + 20))
		{
			frame_start_millis = temp_millis;
			showPulseAtTarget(RgbColor(255, 0, 0), RgbColor(8, 0, 0), temp_millis, ERROR_PULSE_PERIOD_MS);
		}
	}
	break;
	}
}

RgbColor LEDController::dimmed(float brightness)
{
	return RgbColor((byte)(color.R * brightness), (byte)(color.G * brightness), (byte)(color.B * brightness));
}

float LEDController::pulse(unsigned long now, unsigned long period_ms)
{
	float phase = (float)(now % period_ms) / period_ms;
	return 0.5 - 0.5 * cos(2 * PI * phase);
}

void LEDController::showPulseAtTarget(RgbColor pulse_color, RgbColor background, unsigned long now, unsigned long period_ms)
{
	float wave = 0.15 + 0.85 * pulse(now, period_ms);
	for (int i = 0; i < LED_STRIPE_PIXELS; i++)
	{
		// full at the target, fading out over 4 pixels to each side
		float closeness = max(1 - abs(i - draft_position) / 4.0, 0.0);
		float brightness = wave * closeness * closeness;
		stripe->SetPixelColor(i, RgbColor(
			(byte)max((float)background.R, pulse_color.R * brightness),
			(byte)max((float)background.G, pulse_color.G * brightness),
			(byte)max((float)background.B, pulse_color.B * brightness)));
	}
	stripe->Show();
}

void LEDController::setColor(byte red, byte green, byte blue)
{
	color = RgbColor(red, green, blue);
}

void LEDController::setProgress(int percent)
{
	progress = constrain(percent, 0, 100);
}

void LEDController::setType(int new_type)
{
	// an unknown mode turns the strip off instead of freezing the last frame
	if (new_type < 0 || new_type >= LED_TYPE_COUNT)
		new_type = LED_TYPE_OFF;
	type = new_type;
	frame = 0;
	//update calling with force attribute
	update(true);
}

void LEDController::setCurrentPosition(float position_in_mm)
{
	//position is measured from very left, but the LED stripe starts at the first pump
	position_in_mm -= FIRST_PUMP_POSITION;
	// Make sure the position in pixels is in the right area
	platform_position = (int) constrain(position_in_mm * LED_STRIPE_PIXELS / LED_STRIPE_LENGTH_MM, 0, LED_STRIPE_PIXELS - 1) ;
}

void LEDController::setTargetPosition(float position_in_mm)
{
	//position is measured from very left, but the LED stripe starts at the first pump
	position_in_mm -= FIRST_PUMP_POSITION;
	// Make sure the position in pixels is in the right area
	draft_position = (int) constrain(position_in_mm * LED_STRIPE_PIXELS / LED_STRIPE_LENGTH_MM, 0, LED_STRIPE_PIXELS - 1) ;
}