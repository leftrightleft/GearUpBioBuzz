package org.firstinspires.ftc.teamcode.org.firstinspires.ftc.teamcode.opModes

import android.util.Log
import com.qualcomm.robotcore.eventloop.opmode.LinearOpMode
import org.firstinspires.ftc.robotcore.external.navigation.AngleUnit
import org.firstinspires.ftc.robotcore.external.navigation.DistanceUnit
import org.firstinspires.ftc.teamcode.GerthaHardwareMap
import org.firstinspires.ftc.teamcode.GerthaHardwareMap.*
import org.firstinspires.ftc.teamcode.ShooterImpl
import org.firstinspires.ftc.teamcode.hardware.RobotPose
import org.firstinspires.ftc.teamcode.org.firstinspires.ftc.teamcode.hardware.PoseSet
import org.firstinspires.ftc.teamcode.org.firstinspires.ftc.teamcode.subsystems.AimingMachine
import org.firstinspires.ftc.teamcode.org.firstinspires.ftc.teamcode.subsystems.DriveMachine
import org.firstinspires.ftc.teamcode.org.firstinspires.ftc.teamcode.subsystems.GamepadState
import org.firstinspires.ftc.teamcode.org.firstinspires.ftc.teamcode.subsystems.IntakeShootMachine
import org.firstinspires.ftc.teamcode.org.firstinspires.ftc.teamcode.subsystems.RampMachine
import org.firstinspires.ftc.teamcode.org.firstinspires.ftc.teamcode.subsystems.RobotState
import org.firstinspires.ftc.teamcode.org.firstinspires.ftc.teamcode.utils.StaticStore
import kotlin.time.Duration.Companion.seconds


abstract class TeleOperation(val isRed: Boolean): LinearOpMode() {
    lateinit var hw: GerthaHardwareMap

    override fun runOpMode() {
        hw = GerthaHardwareMap(hardwareMap)
        val FUDGE = if (isRed) -4 else 4
        val poseSet = PoseSet(isRed)
        val driveMachine = DriveMachine(hw)
        val robotState = RobotState(hw, isRed, poseSet = poseSet)
        val gamepadState = GamepadState(gamepad1, gamepad2)
        val aimingMachine = AimingMachine(hw, poseSet, robotState)
        val intakeShootMachine = IntakeShootMachine(hw)
        val rampMachine = RampMachine(hw)

        if (StaticStore.duration() > 30.seconds) {
            hw.pinpoint.resetPosAndIMU()
            hw.pollenTurretEncoder.reset()
        }

        robotState.update()

        waitForStart()

        driveMachine.init(robotState)
        intakeShootMachine.init()
        rampMachine.init()
        aimingMachine.init()
        robotState.liveUpdate = true

        hw.pinpoint.position = RobotPose(robotState.ppX, robotState.ppY + FUDGE, robotState.ppThetaRad).asPose2D
        while (opModeInInit()){
            robotState.update()
        }
        while (opModeIsActive()) {

            val start = System.nanoTime()

            robotState.update()
            gamepadState.update()
            driveMachine.update(robotState, gamepadState)
            intakeShootMachine.update(robotState, gamepadState)
            rampMachine.update(gamepadState)
            aimingMachine.update(robotState, gamepadState)

            if (gamepadState.start1) {
                hw.pinpoint.setHeading(0.0, AngleUnit.RADIANS);
            }

            if (gamepadState.a2 || gamepadState.a1) {
                robotState.rightHive = !robotState.rightHive
            }

            if (gamepadState.back2) {
                hw.pinpoint.position = RobotPose(poseSet.CORNER_START.x, poseSet.CORNER_START.y + FUDGE, poseSet.CORNER_START.a).asPose2D
                robotState.update()
            }

            if (gamepadState.dpadUp2){
                aimingMachine.EXTRA += 20
            }
            if (gamepadState.dpadDown2){
                aimingMachine.EXTRA -= 20
            }

            if (gamepadState.y2) {
                hw.pinpoint.position = RobotPose(poseSet.CLOSE_START.x, poseSet.CLOSE_START.y + FUDGE, poseSet.CLOSE_START.a).asPose2D

                robotState.update()
            }

            telemetry.addData("distance", distance(robotState, poseSet))
            telemetry.addData("aimingMode", aimingMachine.state)
            telemetry.addData("rightHive", robotState.rightHive)
            telemetry.addLine("XYA: (%.2f %.2f)".format(robotState.ppX, robotState.ppY, robotState.ppThetaDeg))
            telemetry.addData("vel", hw.pollenShooter.velocity)
            telemetry.addData("power", hw.pollenShooter.power)
            telemetry.addData("EXTRA", aimingMachine.EXTRA)
            telemetry.update()

            Log.i("loopTime", ((System.nanoTime()-start)/1e9).toString())
        }

        StaticStore.mark()

    }
}