#include "LEDController.h"

LEDController::LEDController(int data_pin_)
{
	data_pin = data_pin_;
	stripe = nullptr;
	//initialize as off state
	type = BALANCE_LED_TYPE_OFF;
	requested_type = BALANCE_LED_TYPE_OFF;
	type_requested = false;
}

void LEDController::begin()
{
	stripe = new NeoPixelBus<NeoGrbFeature, Neo800KbpsMethod>(BALANCE_LED_PIXEL_COUNT, data_pin);
	//force writing the state
	applyType(BALANCE_LED_TYPE_OFF);
}

void LEDController::update(bool force)
{
	if (stripe == nullptr)
		return;
	// take over a mode set by the I2C interrupt since the last update
	noInterrupts();
	bool requested = type_requested;
	byte new_type = requested_type;
	type_requested = false;
	interrupts();
	if (requested)
	{
		applyType(new_type);
		return;
	}

	unsigned long temp_millis = millis();

	switch (type)
	{

	case BALANCE_LED_TYPE_CONTINOUS:
	{
		if (force)
		{
			stripe->ClearTo({0, 255, 0});
			stripe->Show();
		}
	}
	break;

	case BALANCE_LED_TYPE_OFF:
	{
		if (force)
		{
			stripe->ClearTo({0, 0, 0});
			stripe->Show();
		}
	}
	break;

	case BALANCE_LED_TYPE_BLINK:
	{
		if (force || temp_millis >= last_change + 1000)
		{
			// blink yellow-green, starting with the on phase
			if (frame == 0)
				stripe->ClearTo({100, 255, 0});
			else
				stripe->ClearTo({0, 0, 0});

			stripe->Show();
			frame = !frame;
			last_change = temp_millis;
		}
	}
	break;

	case BALANCE_LED_TYPE_ROTATE:
	{
		if (force || temp_millis > frame_start_millis + 100)
		{
			if (!force)
				frame++;
			if (frame >= 3)
				frame = 0;
			frame_start_millis = temp_millis;
			for (int i = 0; i < BALANCE_LED_PIXEL_COUNT; i++)
			{
				RgbColor color = {0, 0, 0};
				if ((i - frame) % 3 == 0)
					color = {0, 255, 0};
				stripe->SetPixelColor(i, color);
			}
			stripe->Show();
		}
	}
	break;

	case BALANCE_LED_TYPE_PULSING:
	{
		if (force || temp_millis > frame_start_millis + 50)
		{
			if (!force)
				frame++;
			if (frame >= 50)
				frame = 0;
			frame_start_millis = temp_millis;
			byte brightness = 255 * (2 * frame / 50.0 - 1) * (2 * frame / 50.0 - 1);
			RgbColor color = {0, brightness, 0};
			stripe->ClearTo(color);
			stripe->Show();
		}
	}
	break;

	case BALANCE_LED_TYPE_CHASE:
	{
		if (force || temp_millis > frame_start_millis + 50)
		{
			int half = BALANCE_LED_PIXEL_COUNT / 2;
			if (!force)
				frame++;
			if (frame >= half)
				frame = 0;
			float pos = frame;
			frame_start_millis = temp_millis;
			for (int i = 0; i < BALANCE_LED_PIXEL_COUNT; i++)
			{
				int dist = abs(i % half - pos);
				if (dist > (half - 1) / 2)
					dist = half - dist;
				float brightness = max(1 - dist / 6.0, 0);
				RgbColor color = {0, (byte)(255 * brightness * brightness), 0};
				stripe->SetPixelColor(i, color);
			}
			stripe->Show();
		}
	}
	break;
	}
}

void LEDController::setType(byte new_type)
{
	// called from the I2C receive interrupt: only note the mode, update() draws
	// it. Drawing here would send the whole strip with interrupts off inside
	// the interrupt, and the strip may not exist yet.
	requested_type = new_type;
	type_requested = true;
}

void LEDController::applyType(byte new_type)
{
	// an unknown mode turns the LEDs off instead of freezing the last frame
	if (new_type >= BALANCE_LED_TYPE_COUNT)
		new_type = BALANCE_LED_TYPE_OFF;
	frame = 0;
	type = new_type;
	//update calling with force attribute
	update(true);
}