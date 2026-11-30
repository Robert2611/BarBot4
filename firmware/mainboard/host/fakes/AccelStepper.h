// Fake AccelStepper for native builds: a stepper without timing. run() and
// runSpeed() take one step towards the target, stop() sets the target to
// the current position (the real one decelerates, which tests don't need).
#ifndef FAKE_ACCEL_STEPPER_H
#define FAKE_ACCEL_STEPPER_H
class AccelStepper
{
public:
    enum MotorInterfaceType
    {
        DRIVER = 1
    };
    AccelStepper(uint8_t = DRIVER, uint8_t = 2, uint8_t = 3) {}
    void setPinsInverted(bool = false, bool = false, bool = false) {}
    void setMaxSpeed(float) {}
    void setAcceleration(float) {}
    void setSpeed(float) {}
    void moveTo(long absolute) { target_ = absolute; }
    bool run() { return step(); }
    bool runSpeed() { return step(); }
    void stop() { target_ = position_; }
    long currentPosition() { return position_; }
    long targetPosition() { return target_; }
    void setCurrentPosition(long position) { position_ = target_ = position; }

private:
    bool step()
    {
        if (position_ == target_) return false;
        position_ += target_ > position_ ? 1 : -1;
        return true;
    }
    long position_ = 0;
    long target_ = 0;
};
#endif
