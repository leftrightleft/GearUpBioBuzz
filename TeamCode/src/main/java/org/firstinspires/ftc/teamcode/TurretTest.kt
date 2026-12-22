package org.firstinspires.ftc.teamcode.org.firstinspires.ftc.teamcode

import com.qualcomm.robotcore.eventloop.opmode.LinearOpMode
import com.qualcomm.robotcore.eventloop.opmode.TeleOp
import com.qualcomm.robotcore.hardware.HardwareMap
import com.qualcomm.robotcore.robot.Robot
import org.firstinspires.ftc.teamcode.GerthaHardwareMap
import org.firstinspires.ftc.teamcode.ShooterImpl
import org.firstinspires.ftc.teamcode.hardware.RobotPose
import org.firstinspires.ftc.teamcode.org.firstinspires.ftc.teamcode.hardware.PoseSet
import org.firstinspires.ftc.teamcode.org.firstinspires.ftc.teamcode.subsystems.GamepadState
import org.firstinspires.ftc.teamcode.org.firstinspires.ftc.teamcode.subsystems.RobotState
import org.firstinspires.ftc.teamcode.org.firstinspires.ftc.teamcode.subsystems.TurretImplPID
import kotlin.concurrent.thread

@TeleOp
class TurretTest: LinearOpMode() {

    lateinit var hw: GerthaHardwareMap

    override fun runOpMode() {

        hw = GerthaHardwareMap(hardwareMap)
        val poseSet = PoseSet(true)
        val robotState = RobotState(hw, poseSet = poseSet)
        val turretImplPID = TurretImplPID(hw, robotState)
        val shooterImpl = ShooterImpl(hw)
        val gamepadState = GamepadState(gamepad1, gamepad2)

        var target = 0.0

        robotState.init(RobotPose(0.0, 0.0, 0.0))

        waitForStart()

        shooterImpl.setTarget(800.0)

        while (opModeIsActive()){
            val start = System.nanoTime()

            shooterImpl.tickShooter()

            if (gamepadState.rt1) {
                target += 90.0
            }
            else if (gamepadState.lt1) {
                target -= 90.0
            }

            if (gamepadState.rb1){
                TurretImplPID.kp += 0.001
            }
            else if (gamepadState.lb1) {
                TurretImplPID.kp -= 0.001
            }

            if (gamepadState.a1) {
                TurretImplPID.ki += 0.0001
            }
            else if (gamepadState.b1) {
                TurretImplPID.ki -= 0.0001
            }

            if (gamepadState.start1) {
                TurretImplPID.kd += 0.00001
            }
            else if (gamepadState.jx1 > 0.5) {
                TurretImplPID.kd -= 0.00001
            }

            if(gamepadState.a2) {
                TurretImplPID.kv += 0.001
            }
            else if (gamepadState.b2) {
                TurretImplPID.kv -= 0.001
            }

            val currentTicks = hw.pollenTurretEncoder.getCurrentPosition()
            telemetry.addData("kv", TurretImplPID.kv)
            telemetry.addData("kp", TurretImplPID.kp)
            telemetry.addData("ki", TurretImplPID.ki)
            telemetry.addData("kd", TurretImplPID.kd*10)
            telemetry.addData("targetDegrees", target)
//            telemetry.addData("ticks", currentTicks)
            telemetry.addData("degrees", currentTicks/ TurretImplPID.TICKS_PER_DEGREE)
            telemetry.update()

//            turretImplPID.targetDeg = target

            robotState.update()
            turretImplPID.update(target)
            gamepadState.update()

            while ((System.nanoTime()-start)/1e9 < 0.055){
                sleep(1)
            }


        }
    }
}