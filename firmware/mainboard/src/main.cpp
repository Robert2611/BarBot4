#include "Arduino.h"
#include "BluetoothSerial.h"
#include "Protocol.h"
#include "Shared.h"
#include "LEDController.h"
#include "Wire.h"
#include "MCP23X17.h"

#include "Configuration.h"
#include "BalanceBoard.h"
#include "StrawBoard.h"
#include "StateMachine.h"
#include "CrusherBoard.h"
#include "SugarBoard.h"
#include "ProtocolCommands.h"
#include "FirmwareUpdate.h"

#define SERIAL_DEBUG

TaskHandle_t BluetoothTask;
TaskHandle_t LEDTask;

BluetoothSerial SerialBT;
BalanceBoard balance;
MixerBoard mixer;
StrawBoard straw_board;
CrusherBoard crusher_board;
SugarBoard sugar_board;

SPIClass hspi(HSPI);
MCP23X17 mcp(PIN_IO_CS, &hspi);

StateMachine state_m(&balance, &mixer, &straw_board, &crusher_board, &sugar_board, &mcp, &SerialBT);

Protocol protocol(&SerialBT);
LEDController LEDContr;
FirmwareUpdate firmware_update;

void DoLEDandBluetoothTask(void *parameters)
{
	for (;;)
	{
		updateProtocol();

		//update LED controller
		LEDContr.setCurrentPosition(state_m.position_in_mm());
		LEDContr.setTargetPosition(state_m.target_position_in_mm());
		LEDContr.update();

		//make sure system tasks have time too
		delay(1);
	}
}

void setup()
{
#ifdef SERIAL_DEBUG
	//start serial communication for debugging
	Serial.begin(115200);
#endif
	LEDContr.begin();
	//Bluetooth device name
	SerialBT.begin("Bar Bot 4.0");
#ifdef SERIAL_DEBUG
	Serial.println("Bluetooth started");
#endif

	//start bluetooth task on core 0, loop runs on core 1
	xTaskCreatePinnedToCore(DoLEDandBluetoothTask, //Task function
							"LEDandBluetoothTask", //Task name
							10000,				   //stack depth
							NULL,				   //parameters
							1,					   //priority
							&BluetoothTask,		   //out: task handle
							0);					   //core

	addCommands();

	Wire.begin();
	//Wire.setClock(50000)
	//disable pullups for i2c
	digitalWrite(SCL, LOW);
	digitalWrite(SDA, LOW);
	hspi.begin();
	state_m.begin();
}

void loop()
{
	state_m.update();
	yield();
}
