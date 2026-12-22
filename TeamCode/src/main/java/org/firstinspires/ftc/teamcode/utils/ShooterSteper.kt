package org.firstinspires.ftc.teamcode.org.firstinspires.ftc.teamcode.utils

import com.qualcomm.robotcore.eventloop.opmode.LinearOpMode
import com.qualcomm.robotcore.eventloop.opmode.TeleOp
import org.firstinspires.ftc.teamcode.GerthaHardwareMap
import org.firstinspires.ftc.teamcode.GerthaHardwareMap.*
import org.firstinspires.ftc.teamcode.ShooterImpl
import org.firstinspires.ftc.teamcode.hardware.RobotPose
import org.firstinspires.ftc.teamcode.org.firstinspires.ftc.teamcode.hardware.PoseSet
import org.firstinspires.ftc.teamcode.org.firstinspires.ftc.teamcode.subsystems.AimingMachine
import org.firstinspires.ftc.teamcode.org.firstinspires.ftc.teamcode.subsystems.GamepadState
import org.firstinspires.ftc.teamcode.org.firstinspires.ftc.teamcode.subsystems.IntakeShootMachine
import org.firstinspires.ftc.teamcode.org.firstinspires.ftc.teamcode.subsystems.RobotState
import org.firstinspires.ftc.teamcode.org.firstinspires.ftc.teamcode.subsystems.TurretImplPID
import kotlin.math.abs

@TeleOp
class ShooterSteper : LinearOpMode() {

    lateinit var hw: GerthaHardwareMap

    override fun runOpMode() {

        var targetVel = 1000.0

        var wasa = false
        var wasb = false
        var wasx = false

        hw = GerthaHardwareMap(hardwareMap)
        val poseSet = PoseSet(true)
        val robotState = RobotState(hw, poseSet = poseSet)
        val gamepadState = GamepadState(gamepad1, gamepad2)
        val shooterImpl = ShooterImpl(hw)
        val intakeShootMachine = IntakeShootMachine(hw)
        val turretImplPID = TurretImplPID(hw, robotState)
        val aimingMachine = AimingMachine(hw, poseSet, robotState)

        waitForStart()

        robotState.init(poseSet.CORNER_START)

        intakeShootMachine.init()

        robotState.liveUpdate = true

        while(opModeIsActive()){
            val start = System.nanoTime()

            val target = aimingMachine.getTargetFromPinpoint(robotState.ppRobotPose)
            gamepadState.update()
            robotState.update()
           // turretImplPID.update(target)
            intakeShootMachine.update(robotState, gamepadState)

            if (gamepad1.right_trigger > 0.5 && !wasa){
                targetVel += 20
            } else if (gamepad1.left_trigger > 0.5 && !wasb){
                targetVel -= 20
            }
            if (gamepad1.x && !wasx){
                robotState.rightHive = !robotState.rightHive
            }
            if (gamepad1.dpad_down) {
                shooterImpl.pushThreshold = 0
            } else {
                shooterImpl.pushThreshold = shooterImpl.defaultPushThreshold
            }
            telemetry.addData("push threshold", shooterImpl.pushThreshold)
            telemetry.addData("RightHive", robotState.rightHive)
            telemetry.addData("TurretTarget", target)
            telemetry.addData("ActualTurret", robotState.currentDeg)


            if (gamepad2.x) {
                hw.pollenBallStop.position = POLLEN_GO
            }
            else if (gamepad2.y) {
                hw.pollenBallStop.position = POLLEN_STOP
            }

            wasa = gamepad1.right_trigger > 0.5
            wasb = gamepad1.left_trigger > 0.5
            wasx = gamepad1.x

//            hw.setPollenVelocity(targetVel)
//            hw.pollenShooter.power = 1.0
            shooterImpl.setTarget(targetVel)
            shooterImpl.tickShooter()


            telemetry.addData("power", hw.pollenShooter.power)
            telemetry.addData("targetVel", targetVel)
            telemetry.addData("actualVel", hw.pollenShooter.velocity)
            telemetry.addData("distance", GerthaHardwareMap.distance(robotState, poseSet))
            telemetry.addLine("XYA: (%.2f %.2f %.2f)".format(robotState.ppX, robotState.ppY, robotState.ppThetaDeg))
            telemetry.update()

            if ((System.nanoTime()-start)/1e9 < 0.055){
                sleep(1)
            }
        }
    }

}